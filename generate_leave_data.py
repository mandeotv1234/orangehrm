import csv
import random
import os
import mysql.connector
from faker import Faker
from datetime import datetime, timedelta
from decimal import Decimal

# --- CONFIGURATION ---
DB_CONFIG = {
    'user': 'root',
    'password': 'secret123',
    'host': '127.0.0.1',
    'port': 3307,
    'database': 'orangehrm'
}

OUTPUT_DIR = "leaves"
fake = Faker()

# List of tables to process (delete order reversed for insert)
TABLES = [
    "ohrm_operational_country",
    "ohrm_leave_type",
    "ohrm_leave_period_history",     # New table 1
    "ohrm_leave_entitlement_type",
    "ohrm_leave_entitlement",
    "ohrm_leave_request",
    "ohrm_leave",
    "ohrm_leave_leave_entitlement",
    "ohrm_leave_comment",            # New table 2
    "ohrm_leave_request_comment"
]

OPERATIONAL_DATA = {
    "VN": ["Annual Leave", "Sick Leave", "Maternity Leave", "Wedding Leave", "Unpaid Leave"],
    "US": ["Paid Time Off (PTO)", "Sick Days", "Bereavement", "Jury Duty", "FMLA"],
    "JP": ["Annual Paid Leave", "Sick/Injured Leave", "Menstrual Leave", "Special Leave"],
    "GB": ["Annual Leave", "Sick Pay", "Maternity Pay", "Paternity Pay"],
    "AU": ["Annual Leave", "Personal/Carer's Leave", "Long Service Leave", "Compassionate Leave"],
    "FR": ["Conges Payes", "RTT", "Maladie", "Maternite"],
    "DE": ["Urlaub", "Krankheit", "Mutterschutz", "Elternzeit"],
    "CN": ["Annual Leave", "Sick Leave", "Marriage Leave", "Funeral Leave"],
    "BR": ["Ferias", "Licenca Saude", "Licenca Maternidade"],
    "CA": ["Vacation", "Personal Days", "Sick Leave"]
}

# Leave status codes: add Pending Approval, Cancelled, Rejected
STATUS_PENDING = 1        # Pending Approval
STATUS_SCHEDULED = 2      # Scheduled
STATUS_TAKEN = 3          # Taken/Approved and used
STATUS_CANCELLED = 4      # Cancelled by user or admin
STATUS_REJECTED = 5       # Rejected by approver


def get_existing_employees():
    """Fetch actual employee IDs from the database"""
    print("[INIT] Fetching employee list from Database...")
    emp_ids = []
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("SELECT emp_number FROM hs_hr_employee WHERE emp_number IS NOT NULL")
        emp_ids = [row[0] for row in cursor.fetchall()]
        conn.close()
        print(f"  -> Found {len(emp_ids)} employees.")
    except mysql.connector.Error as err:
        print(f"[ERROR] Could not connect to DB: {err}")
    return emp_ids


def clear_tables(cursor):
    """Delete old data from configured tables"""
    print("[CLEANUP] Deleting old data...")
    cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
    for table in reversed(TABLES):
        cursor.execute(f"DELETE FROM {table}")
        cursor.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1")
        print(f"  -> Cleared table {table}")
    cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")


def generate_data(valid_emp_ids):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if not valid_emp_ids:
        print("[STOP] No employees found in DB.")
        return None

    # --- 1. OPERATIONAL COUNTRY & LEAVE TYPE ---
    op_countries = []
    leave_types = []
    op_id_counter = 1
    leave_type_id_counter = 1
    leave_type_map = []

    for code, types in OPERATIONAL_DATA.items():
        op_countries.append({"id": op_id_counter, "country_code": code})
        current_type_ids = []
        # Ensure global uniqueness of leave type names: if a name already
        # exists for another country, append the country code (e.g. "Annual Leave (VN)").
        # Use a seen set maintained outside this loop.
        try:
            seen_names
        except NameError:
            seen_names = set()
        for name in types:
            # Make name unique if already used elsewhere
            unique_name = name
            if unique_name in seen_names:
                unique_name = f"{name} ({code})"
                # if still collides (unlikely), append numeric suffix
                suffix = 1
                while unique_name in seen_names:
                    unique_name = f"{name} ({code})-{suffix}"
                    suffix += 1

            leave_types.append({
                "id": leave_type_id_counter,
                "name": unique_name,
                "deleted": 0,
                "exclude_in_reports_if_no_entitlement": 0,
                "operational_country_id": op_id_counter
            })
            seen_names.add(unique_name)
            current_type_ids.append(leave_type_id_counter)
            leave_type_id_counter += 1
        leave_type_map.append(current_type_ids)
        op_id_counter += 1

    # --- 2. LEAVE PERIOD HISTORY (New table) ---
    # Simulate leave period history (usually starts on Jan 1)
    period_history = []
    hist_id = 1
    for year in range(2023, 2026):  # 2023, 2024, 2025
        period_history.append({
            "id": hist_id,
            "leave_period_start_month": 1,  # Month 1
            "leave_period_start_day": 1,    # Day 1
            "created_at": f"{year}-01-01"
        })
        hist_id += 1

    # --- 3. ENTITLEMENT TYPE ---
    ent_types = [
        {"id": 1, "name": "Added", "is_editable": 1},
        {"id": 2, "name": "Accrued", "is_editable": 0}
    ]

    # --- 4. LEAVE ENTITLEMENT ---
    entitlements = []
    ent_id_counter = 1
    valid_entitlements = []
    target_employees = valid_emp_ids[:100] if len(valid_emp_ids) > 100 else valid_emp_ids

    for emp_id in target_employees:
        type_group = random.choice(leave_type_map)
        l_type_id = random.choice(type_group)
        days_total = Decimal(random.choice([12.0, 15.0, 20.0]))

        ent_row = {
            "id": ent_id_counter,
            "emp_number": emp_id,
            "no_of_days": days_total,
            "days_used": Decimal(0.0),
            "leave_type_id": l_type_id,
            "from_date": "2025-01-01 00:00:00",
            "to_date": "2025-12-31 23:59:59",
            "credited_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "note": "Annual Allocation",
            "entitlement_type": 1,
            "deleted": 0,
            "created_by_id": 1
        }
        entitlements.append(ent_row)
        valid_entitlements.append(ent_row)
        ent_id_counter += 1

    # --- 5. REQUESTS, LEAVES & COMMENTS ---
    requests = []
    leaves = []
    leave_leave_ents = []
    req_comments = []
    leave_comments = []  # List containing comments for each leave day

    req_id_counter = 1
    leave_id_counter = 1
    link_id_counter = 1
    leave_comment_id_counter = 1

    num_requests = 150 if len(valid_entitlements) > 0 else 0

    for _ in range(num_requests):
        ent = random.choice(valid_entitlements)
        start_date = fake.date_between(start_date='-6m', end_date='+6m')
        duration = random.randint(1, 5)

        req_row = {
            "id": req_id_counter,
            "leave_type_id": ent['leave_type_id'],
            "date_applied": datetime.now().strftime("%Y-%m-%d"),
            "emp_number": ent['emp_number']
        }
        requests.append(req_row)

        current_date = start_date
        # Choose among 5 possible statuses with weights.
        # Heavier weight for TAKEN to keep behavior similar to previous (about 70%).
        status = random.choices(
            [STATUS_TAKEN, STATUS_SCHEDULED, STATUS_PENDING, STATUS_CANCELLED, STATUS_REJECTED],
            weights=[70, 15, 8, 5, 2],
            k=1
        )[0]

        for d in range(duration):
            leave_row = {
                "id": leave_id_counter,
                "date": current_date.strftime("%Y-%m-%d"),
                "length_hours": Decimal(8.00),
                "length_days": Decimal(1.0000),
                "status": status,
                "leave_request_id": req_id_counter,
                "leave_type_id": ent['leave_type_id'],
                "emp_number": ent['emp_number'],
                "start_time": "09:00:00",
                "end_time": "18:00:00",
                "duration_type": 0
            }
            leaves.append(leave_row)

            # --- LOGIC: LEAVE COMMENT (New table) ---
            # Randomly 15% of leave days will have a specific comment (e.g., "Late", "Left early")
            if random.random() < 0.15:
                leave_comments.append({
                    "id": leave_comment_id_counter,
                    "leave_id": leave_id_counter,  # Link to ohrm_leave.id
                    "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "created_by_id": 1,
                    "created_by_emp_number": 1,  # Can be NULL
                    "comments": fake.sentence(nb_words=6)
                })
                leave_comment_id_counter += 1

            # Logic to deduct entitlement
            if status == STATUS_TAKEN:
                ent['days_used'] += Decimal(1.0)
                link_row = {
                    "id": link_id_counter,
                    "leave_id": leave_id_counter,
                    "entitlement_id": ent['id'],
                    "length_days": Decimal(1.0000)
                }
                leave_leave_ents.append(link_row)
                link_id_counter += 1

            leave_id_counter += 1
            current_date += timedelta(days=1)

        # Comment for the request (whole leave request)
        if random.random() < 0.2:
            req_comments.append({
                "id": len(req_comments) + 1,
                "leave_request_id": req_id_counter,
                "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "created_by_id": 1,
                "created_by_emp_number": 1,
                "comments": fake.sentence()
            })

        req_id_counter += 1

    return {
        "ohrm_operational_country": op_countries,
        "ohrm_leave_type": leave_types,
        "ohrm_leave_period_history": period_history,  # Data for new table 1
        "ohrm_leave_entitlement_type": ent_types,
        "ohrm_leave_entitlement": entitlements,
        "ohrm_leave_request": requests,
        "ohrm_leave": leaves,
        "ohrm_leave_leave_entitlement": leave_leave_ents,
        "ohrm_leave_comment": leave_comments,        # Data for new table 2
        "ohrm_leave_request_comment": req_comments
    }


def save_csv_files(all_data):
    if not all_data: return
    for table_name, rows in all_data.items():
        if not rows: continue
        filename = os.path.join(OUTPUT_DIR, f"{table_name}.csv")
        try:
            with open(filename, mode='w', encoding='utf-8', newline='') as file:
                writer = csv.DictWriter(file, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            print(f"[CSV] Created: {filename} ({len(rows)} rows)")
        except Exception as e:
            print(f"[CSV ERROR] {table_name}: {e}")


def import_to_db(all_data):
    if not all_data: return
    print("\n[DB] Starting DB connection and import...")
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        clear_tables(cursor)

        for table_name in TABLES:
            rows = all_data.get(table_name, [])
            if not rows: continue

            print(f"  -> Importing {table_name} ({len(rows)} rows)...")
            columns = ', '.join(rows[0].keys())
            placeholders = ', '.join(['%s'] * len(rows[0]))
            sql = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"

            values = [list(row.values()) for row in rows]
            cursor.executemany(sql, values)
            conn.commit()

        print("[DB] DATA IMPORT COMPLETE!")
    except mysql.connector.Error as err:
        print(f"[DB ERROR] {err}")
    finally:
        if conn: conn.close()


if __name__ == "__main__":
    print("--- GENERATING FULL LEAVE DATA V2 ---")
    real_emp_ids = get_existing_employees()
    data = generate_data(real_emp_ids)
    if data:
        save_csv_files(data)
        import_to_db(data)
