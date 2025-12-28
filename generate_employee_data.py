import csv
import random
import binascii
import os
import requests
import urllib.parse
import mysql.connector
import re
from faker import Faker
from datetime import datetime, timedelta

# --- CONFIG ---
DB_CONFIG = {
    'user': 'orangehrm',
    'password': 'Vlchinsu1234*',
    'host': '136.111.89.107',
    'port': 3306,
    'database': 'orangehrm'
}

OUTPUT_DIR = "employees"
fake = Faker()
NUM_EMPLOYEES = 100
DEFAULT_PASSWORD = "$2y$12$dGFM.OdwDvE6TBBYuW3ZqeK4XAmfWxmIkMhGdtppGLPdR97pbHyuG"

# Order to delete tables (to avoid foreign key errors)
TABLES_ORDER_DELETE = [
    "hs_hr_emp_reportto",
    "ohrm_user",
    "hs_hr_emp_picture",
    "hs_hr_employee",
    "ohrm_job_title",
    "ohrm_employment_status",
    "ohrm_subunit"
]

# --- DATA CONFIG ---
JOB_TITLES = [
    {"title": "Chief Executive Officer (CEO)", "desc": "Top executive"},
    {"title": "CTO", "desc": "Chief Technology Officer"},
    {"title": "Project Manager", "desc": "Manages projects"},
    {"title": "Senior Software Engineer", "desc": "Lead developer"},
    {"title": "Software Engineer", "desc": "Developer"},
    {"title": "QA Engineer", "desc": "Quality Assurance"},
    {"title": "DevOps Engineer", "desc": "CI/CD and Infrastructure"},
    {"title": "HR Manager", "desc": "Human Resources Head"},
    {"title": "Sales Representative", "desc": "Client acquisition"}
]

EMP_STATUSES = ["Full-Time Permanent", "Full-Time Contract", "Internship", "Freelance"]

SUBUNITS = [
    ("OrangeHRM", None),
    ("Administration", "OrangeHRM"),
    ("Engineering", "OrangeHRM"),
    ("Sales", "OrangeHRM"),
    ("Development", "Engineering"),
    ("QA", "Engineering")
]

# Realistic country codes (for coun_code)
COUNTRY_CODES = ["VN", "US", "JP", "KR", "SG", "GB", "AU", "DE", "FR", "CN"]

# Salary Grades (simulated)
SALARY_GRADES = ["SAL-001", "SAL-002", "SAL-003", "SAL-EXEC"]

# Ethnic/Race (simulated text)
ETHNIC_CODES = ["Asian", "White", "Black", "Hispanic", "Mixed"]

# --- HEADERS CSV ---
HEADERS_JOB = ["id", "job_title", "job_description", "note", "is_deleted"]
HEADERS_STATUS = ["id", "name"]
HEADERS_SUBUNIT = ["id", "name", "unit_id", "description", "lft", "rgt", "level"]
HEADERS_EMP = [
    "emp_number", "employee_id", "emp_lastname", "emp_firstname", "emp_middle_name",
    "emp_nick_name", "emp_smoker", "ethnic_race_code", "emp_birthday", "nation_code",
    "emp_gender", "emp_marital_status", "emp_ssn_num", "emp_sin_num", "emp_other_id",
    "emp_dri_lice_num", "emp_dri_lice_exp_date", "emp_military_service", "emp_status",
    "job_title_code", "eeo_cat_code", "work_station", "emp_street1", "emp_street2",
    "city_code", "coun_code", "provin_code", "emp_zipcode", "emp_hm_telephone",
    "emp_mobile", "emp_work_telephone", "emp_work_email", "sal_grd_code", "joined_date",
    "emp_oth_email", "termination_id", "custom1", "custom2", "custom3", "custom4",
    "custom5", "custom6", "custom7", "custom8", "custom9", "custom10", "purged_at"
]
HEADERS_PIC = ["emp_number", "epic_picture", "epic_filename", "epic_type", "epic_file_size", "epic_file_width", "epic_file_height"]
HEADERS_USER = ["id", "user_role_id", "emp_number", "user_name", "user_password", "deleted", "status", "date_entered", "date_modified", "modified_user_id", "created_by"]
HEADERS_REPORT = ["erep_sup_emp_number", "erep_sub_emp_number", "erep_reporting_mode"]

# Default 1x1 PNG as fallback (in case AI fetch fails)
REAL_PNG_HEX = "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc000000301010018dd8d660000000049454e44ae426082"

def sanitize_phone_number(raw):
    """Sanitize phone number so it only contains digits and the allowed characters: + - / ( )

    Also strip common extension markers (e.g. 'x123', 'ext 123', 'extension 123').
    Removes everything from the first extension marker onward, then keeps only allowed characters.
    Returns an empty string if input is falsy.
    """
    if not raw:
        return ""
    # Normalize and remove common extension markers and anything after them
    lowered = raw.lower()
    # find extension markers: 'x', 'ext', 'extension' (as separate tokens or followed by dot/spaces)
    ext_match = re.search(r"\b(x|ext|extension)\b|x(?=\d)|ext\.?\s*\d", lowered)
    cut_pos = ext_match.start() if ext_match else None
    if cut_pos is not None:
        # truncate original raw at the same position (to preserve original chars before extension)
        raw = raw[:cut_pos]

    allowed = set("0123456789+-/()")
    cleaned = ''.join(ch for ch in raw if ch in allowed)
    return cleaned

def fetch_image_from_pollinations(prompt):
    """Download AI image"""
    encoded_prompt = urllib.parse.quote(prompt)
    seed = random.randint(0, 999999)
    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=512&height=512&model=flux&seed={seed}"
    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 200: return resp.content
    except: pass
    return None

def get_gendered_images():
    """Fetch or load male/female images"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    images = {}
    prompts = {
        'male': 'professional portrait photo of a corporate asian businessman, white background',
        'female': 'professional portrait photo of a corporate asian businesswoman, white background'
    }

    default_blob = binascii.unhexlify(REAL_PNG_HEX)
    images['male'] = default_blob
    images['female'] = default_blob

    for gender, prompt in prompts.items():
        path = os.path.join(OUTPUT_DIR, f'person_{gender}.png')
        if os.path.exists(path):
            with open(path, 'rb') as f: images[gender] = f.read()
        else:
            print(f"[GEN] Downloading AI image for {gender}...")
            blob = fetch_image_from_pollinations(prompt)
            if blob:
                with open(path, 'wb') as f: f.write(blob)
                images[gender] = blob
    return images


def clear_existing_data():
    """Clear old data from the database"""
    print("[DB] Clearing old data...")
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()
    cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")

    for table in TABLES_ORDER_DELETE:
        if table in ["ohrm_job_title", "ohrm_employment_status", "ohrm_subunit", "hs_hr_emp_reportto"]:
            cursor.execute(f"DELETE FROM {table}")
            cursor.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1")
        elif table == "hs_hr_employee":
            cursor.execute(f"DELETE FROM {table} WHERE emp_number >= 2")
        elif table == "ohrm_user":
            cursor.execute(f"DELETE FROM {table} WHERE id >= 2")
        elif table == "hs_hr_emp_picture":
            cursor.execute(f"DELETE FROM {table} WHERE emp_number >= 2")

    cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
    conn.commit()
    conn.close()
    print("[DB] Cleanup done.")

def generate_metadata():
    # 1. Job Titles
    jobs = []
    for i, j in enumerate(JOB_TITLES, 1):
        jobs.append({"id": i, "job_title": j["title"], "job_description": j["desc"], "note": "", "is_deleted": 0})

    # 2. Status
    statuses = []
    for i, s in enumerate(EMP_STATUSES, 1):
        statuses.append({"id": i, "name": s})

    # 3. Subunits
    subunits = []
    counter = 1
    for i, (name, parent_name) in enumerate(SUBUNITS, 1):
        subunits.append({
            "id": i, "name": name, "unit_id": f"UNIT_{i}",
            "description": f"{name} Department",
            "lft": counter, "rgt": counter + 1, "level": 1 if not parent_name else 2
        })
        counter += 2

    return jobs, statuses, subunits

def generate_employees(jobs, statuses, subunits, images):
    employees = []
    pictures = []
    users = []
    report_to = []

    job_ids = [j['id'] for j in jobs]
    status_ids = [s['id'] for s in statuses]
    subunit_ids = [s['id'] for s in subunits]
    supervisor_ids = []

    for i in range(2, NUM_EMPLOYEES + 2):
        gender = random.choice([1, 2]) # 1: Male, 2: Female
        lastname = fake.last_name()
        firstname = fake.first_name_male() if gender == 1 else fake.first_name_female()
        middlename = fake.first_name_male() if gender == 1 else fake.first_name_female()

        # Diverse marital statuses
        marital = random.choice(["Single", "Married", "Divorced", "Other"])

        # Nickname: first name + random two-digit number
        nickname = f"{firstname}{random.randint(10,99)}"

        # Job Title & Supervisor check
        job_id = random.choice(job_ids)
        job_title = next((j['job_title'] for j in jobs if j['id'] == job_id), "")
        if "Manager" in job_title or "CEO" in job_title or "CTO" in job_title:
            supervisor_ids.append(i)

        # Drivers License Exp Date
        dl_exp = fake.date_between(start_date='+1y', end_date='+10y').strftime("%Y-%m-%d")

        emp = {
            "emp_number": i,
            "employee_id": f"{i:04d}",
            "emp_lastname": lastname,
            "emp_firstname": firstname,
            "emp_middle_name": middlename,
            "emp_nick_name": nickname,   # Filled
            "emp_smoker": random.choice([0, 1]),
            "ethnic_race_code": random.choice(ETHNIC_CODES), # Filled (simulated text)
            "emp_birthday": fake.date_of_birth(minimum_age=22, maximum_age=60).strftime("%Y-%m-%d"),
            "nation_code": random.randint(1, 193), # Numeric country code
            "emp_gender": gender,
            "emp_marital_status": marital, # Filled
            "emp_ssn_num": fake.ssn(),     # Filled
            "emp_sin_num": fake.numerify(text="###-###-###"), # Filled
            "emp_other_id": f"OTHER-{random.randint(1000,9999)}",
            "emp_dri_lice_num": fake.bothify(text='DL-########'),
            "emp_dri_lice_exp_date": dl_exp,
            "emp_military_service": random.choice(["None", "None", "Army", "Navy"]), # Filled
            "emp_status": random.choice(status_ids),
            "job_title_code": job_id,
            "eeo_cat_code": None, # KEEP NULL
            "work_station": random.choice(subunit_ids),
            # Address & Contact
            "emp_street1": fake.street_address(),
            "emp_street2": fake.secondary_address(), # Filled
            "city_code": fake.city(),                # Use city name for city_code (text)
            "coun_code": random.choice(COUNTRY_CODES), # Filled VN, US...
            "provin_code": fake.state_abbr(),        # Filled
            "emp_zipcode": fake.zipcode(),           # Filled
            "emp_hm_telephone": sanitize_phone_number(fake.phone_number())[:15],
            "emp_mobile": sanitize_phone_number(fake.phone_number())[:15],
            "emp_work_telephone": sanitize_phone_number(fake.phone_number())[:15],
            "emp_work_email": f"{firstname}.{lastname}@orangehrm.com".lower(),
            "sal_grd_code": random.choice(SALARY_GRADES), # Filled (text code)
            "joined_date": fake.date_between(start_date='-5y', end_date='today').strftime("%Y-%m-%d"),
            "emp_oth_email": fake.email(),           # Filled secondary email
            "termination_id": None, # KEEP NULL
            # Custom Fields
            "custom1": random.choice(["O+", "A-", "B+", "AB"]), # Blood Type
            "custom2": random.choice(["S", "M", "L", "XL"]),    # Shirt Size
            "custom3": fake.job(), # Previous Job
            "custom4": "", "custom5": "", "custom6": "",
            "custom7": "", "custom8": "", "custom9": "", "custom10": "",
            "purged_at": None
        }
        employees.append(emp)

        # Picture
        img_blob = images['male'] if gender == 1 else images['female']
        pictures.append({
            "emp_number": i, "epic_picture": img_blob,
            "epic_filename": "avatar.png", "epic_type": "image/png",
            "epic_file_size": str(len(img_blob)), "epic_file_width": "200", "epic_file_height": "200"
        })

        # User
        users.append({
            "id": i, "user_role_id": 2, "emp_number": i,
            "user_name": f"{firstname}{lastname}".lower(), "user_password": DEFAULT_PASSWORD,
            "deleted": 0, "status": 1,
            "date_entered": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "date_modified": None, "modified_user_id": None, "created_by": 1
        })

    # Reporting Structure
    for emp in employees:
        e_id = emp['emp_number']
        if e_id not in supervisor_ids and supervisor_ids:
            boss_id = random.choice(supervisor_ids)
            if boss_id != e_id:
                report_to.append({
                    "erep_sup_emp_number": boss_id,
                    "erep_sub_emp_number": e_id,
                    "erep_reporting_mode": 1
                })

    return employees, pictures, users, report_to

def save_csv(data, filename, headers):
    if not data: return
    path = os.path.join(OUTPUT_DIR, filename)

    processed = []
    for row in data:
        new_row = {}
        for k, v in row.items():
            if v is None: new_row[k] = ""
            elif isinstance(v, bytes): new_row[k] = f"0x{binascii.hexlify(v).decode('utf-8')}"
            else: new_row[k] = v
        processed.append(new_row)

    with open(path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        writer.writerows(processed)
    print(f"[CSV] Saved {filename}")

def import_db(table, data):
    if not data: return
    print(f"[DB] Importing {table}...")
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    cols = ', '.join(data[0].keys())
    placeholders = ', '.join(['%s'] * len(data[0]))
    sql = f"INSERT INTO {table} ({cols}) VALUES ({placeholders})"

    vals = [list(r.values()) for r in data]
    try:
        cursor.executemany(sql, vals)
        conn.commit()
        print(f"  -> Imported {cursor.rowcount} rows.")
    except Exception as e:
        print(f"  -> ERROR: {e}")
    conn.close()

if __name__ == "__main__":
    print("--- STARTING FULL EMPLOYEE GENERATION V3 ---")

    clear_existing_data()

    jobs, statuses, subunits = generate_metadata()
    images = get_gendered_images()

    employees, pics, users, report_to = generate_employees(jobs, statuses, subunits, images)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    save_csv(jobs, "ohrm_job_title.csv", HEADERS_JOB)
    save_csv(statuses, "ohrm_employment_status.csv", HEADERS_STATUS)
    save_csv(subunits, "ohrm_subunit.csv", HEADERS_SUBUNIT)
    save_csv(employees, "hs_hr_employee.csv", HEADERS_EMP)
    save_csv(pics, "hs_hr_emp_picture.csv", HEADERS_PIC)
    save_csv(users, "ohrm_user.csv", HEADERS_USER)
    save_csv(report_to, "hs_hr_emp_reportto.csv", HEADERS_REPORT)

    import_db("ohrm_job_title", jobs)
    import_db("ohrm_employment_status", statuses)
    import_db("ohrm_subunit", subunits)
    import_db("hs_hr_employee", employees)
    import_db("hs_hr_emp_picture", pics)
    import_db("ohrm_user", users)
    import_db("hs_hr_emp_reportto", report_to)

    print("--- COMPLETED SUCCESSFULLY ---")
