from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import json
import os
import uuid
import datetime
import hashlib
from werkzeug.utils import secure_filename
from pathlib import Path
from functools import wraps
import tempfile
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

# ============================================================
# EMAIL CONFIG  (100% Working Gmail + App Password)
# ============================================================
SENDER_EMAIL = "ramya1801g@gmail.com"
APP_PASSWORD = "dbps ttnz vupj biru"   # your 16-char Gmail App Password

def send_email(to_email, subject, message, html=False):
    """
    Sends an email using Gmail SMTP.
    Returns True if sent successfully, otherwise False.
    """
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SENDER_EMAIL
        msg["To"] = to_email

        if html:
            part = MIMEText(message, "html")
        else:
            part = MIMEText(message, "plain")

        msg.attach(part)

        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=20) as server:
            server.login(SENDER_EMAIL, APP_PASSWORD)
            server.send_message(msg)

        print(f"[EMAIL SENT] → {to_email}")
        return True

    except Exception as e:
        print("[EMAIL ERROR]", repr(e))
        return False


# ============================================================
# FILE PATHS & BASE STRUCTURE
# ============================================================
BASE_DIR = Path(__file__).parent
ROOT = BASE_DIR.parent

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
IDEA_DIR = UPLOAD_DIR / "idea_files"
ABSTRACT_DIR = UPLOAD_DIR / "abstract_files"
PROTO_DIR = UPLOAD_DIR / "prototype_files"

for d in (DATA_DIR, UPLOAD_DIR, IDEA_DIR, ABSTRACT_DIR, PROTO_DIR):
    d.mkdir(parents=True, exist_ok=True)

PROJECTS_FILE = DATA_DIR / "projects.json"
JUDGES_FILE = DATA_DIR / "judges.json"
DEPTS_FILE = DATA_DIR / "departments.json"
TOKENS_FILE = DATA_DIR / "tokens.json"

ALLOWED_UPLOAD_FOLDERS = {
    "idea_files": IDEA_DIR,
    "abstract_files": ABSTRACT_DIR,
    "prototype_files": PROTO_DIR,
}

# ============================================================
# JSON HELPERS
# ============================================================
def ensure_file(path, default):
    if not path.exists():
        save_json(path, default)

def load_json(path):
    ensure_file(path, [] if path.name != "tokens.json" else {})
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    tmp_fd, tmp_path = tempfile.mkstemp(dir=str(path.parent))
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as tf:
            json.dump(data, tf, indent=2, ensure_ascii=False)
        os.replace(tmp_path, str(path))
    finally:
        if os.path.exists(tmp_path):
            try: os.remove(tmp_path)
            except: pass

# ============================================================
# INIT FILES (default users etc.)
# ============================================================
ensure_file(PROJECTS_FILE, [])
ensure_file(JUDGES_FILE, [
    {"username": "superadmin", "password": "admin123", "role": "super_admin"},
    {"username": "ramyagovindharaj", "password": "Ramya@2006", "role": "dept_admin", "dept": "All"}
])
ensure_file(DEPTS_FILE, [])
ensure_file(TOKENS_FILE, {})

# ============================================================
# UTILITIES
# ============================================================
def now_iso(): return datetime.datetime.utcnow().isoformat()
def short_id(): return uuid.uuid4().hex
def gen_token(): return hashlib.sha256((str(uuid.uuid4()) + now_iso()).encode()).hexdigest()

# ============================================================
# SCORING ENGINE
# ============================================================
import re
def tokenize(text):
    return set(re.findall(r"[a-zA-Z0-9]+", (text or "").lower()))

def jaccard(a, b):
    return len(a & b) / (len(a | b) + 1e-9) if a and b else 0

KEYWORD_BONUSES = {
    "ai": 8, "machine": 6, "learning": 6, "deep": 6,
    "blockchain": 7, "iot": 6, "health": 6, "education": 5,
    "cv": 5, "nlp": 6, "automation": 5
}

def calculate_score(idea, abstract):
    idea_tokens = tokenize(idea)
    abs_tokens = tokenize(abstract)

    projects = load_json(PROJECTS_FILE)
    max_sim = max((jaccard(idea_tokens, tokenize(p.get("idea", ""))) for p in projects), default=0)
    novelty = 1 - max_sim

    len_score = (min(1, len(idea_tokens)/12)*0.4 +
                 min(1, len(abs_tokens)/80)*0.6)

    kw_score = min(20, sum(b for k,b in KEYWORD_BONUSES.items()
                    if k in idea_tokens or k in abs_tokens)) / 20

    final = 100 * (0.5 * novelty + 0.35 * len_score + 0.15 * kw_score)
    return int(max(1, min(100, round(final))))

# ============================================================
# DEPARTMENTS
# ============================================================
def create_department(name):
    depts = load_json(DEPTS_FILE)
    token = hashlib.sha256((name + str(uuid.uuid4())).encode()).hexdigest()[:16]
    rec = {"id": short_id(), "name": name, "token": token}
    depts.append(rec)
    save_json(DEPTS_FILE, depts)
    return rec

def get_dept_by_token(token):
    for d in load_json(DEPTS_FILE):
        if d["token"] == token:
            return d
    return None

# ============================================================
# AUTH SYSTEM
# ============================================================
def create_session(username, hours=8):
    tokens = load_json(TOKENS_FILE)
    t = gen_token()
    tokens[t] = {
        "username": username,
        "expires": (datetime.datetime.utcnow() + datetime.timedelta(hours=hours)).isoformat()
    }
    save_json(TOKENS_FILE, tokens)
    return t

def validate_session(token):
    tokens = load_json(TOKENS_FILE)
    if token not in tokens:
        return None

    rec = tokens[token]
    if datetime.datetime.fromisoformat(rec["expires"]) < datetime.datetime.utcnow():
        tokens.pop(token)
        save_json(TOKENS_FILE, tokens)
        return None

    return rec["username"]

def require_role(roles):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return jsonify({"error": "Unauthorized"}), 401

            token = auth.split()[1]
            user = validate_session(token)
            if not user:
                return jsonify({"error": "Session expired"}), 401

            users = load_json(JUDGES_FILE)
            u = next((x for x in users if x["username"] == user), None)

            if not u or u["role"] not in roles:
                return jsonify({"error": "Access denied"}), 403

            request.user = u
            return func(*args, **kwargs)
        return wrapper
    return decorator


# ============================================================
# FLASK INIT
# ============================================================
app = Flask(__name__, static_folder=str(ROOT / "frontend"), static_url_path="")
CORS(app)

# ============================================================
# ROUTES
# ============================================================

@app.route("/")
def home():
    return "Hackathon backend running"


# ---------------------- LOGIN ----------------------
@app.route("/login", methods=["POST"])
def login():
    data = request.json or {}
    username = data.get("username")
    password = data.get("password")

    for u in load_json(JUDGES_FILE):
        if u["username"] == username and u["password"] == password:
            token = create_session(username)
            return jsonify({
                "token": token,
                "role": u.get("role"),
                "dept": u.get("dept", "")
            })

    return jsonify({"error": "invalid"}), 401


# ---------------------- CREATE DEPARTMENT ----------------------
@app.route("/admin/create_department", methods=["POST"])
@require_role(["super_admin"])
def api_create_dept():
    name = (request.json or {}).get("name")
    if not name:
        return jsonify({"error": "name required"}), 400

    dep = create_department(name)
    return jsonify({
        "message": "Department created",
        "department": dep,
        "link": f"dept-landing.html?dept={dep['token']}"
    })


# ---------------------- AUTO-CREATE DEPT TOKEN ----------------------
@app.route("/dept/autocreate", methods=["POST"])
def dept_autocreate():
    data = request.json or {}
    dept_name = data.get("name")
    if not dept_name:
        return jsonify({"error": "name required"}), 400

    depts = load_json(DEPTS_FILE)
    for d in depts:
        if d["name"].lower() == dept_name.lower():
            return jsonify({"exists": True, "token": d["token"]})

    new_dep = create_department(dept_name)
    return jsonify({
        "exists": False,
        "token": new_dep["token"],
        "message": "Department created"
    })


# ---------------------- STUDENT SUBMISSION ----------------------
@app.route("/rank", methods=["POST"])
def rank_projects():
    student_name = request.form.get("student_name", "").strip()
    email = request.form.get("email", "").strip()
    idea = request.form.get("idea", "").strip()
    abstract = request.form.get("abstract", "").strip()
    dept_token = request.form.get("dept_token", "").strip()

    dept = get_dept_by_token(dept_token)
    if not dept:
        return jsonify({"error": "invalid department token"}), 400

    def save_file(key, folder):
        if key in request.files:
            f = request.files[key]
            if f and f.filename:
                filename = f"{uuid.uuid4().hex}_{secure_filename(f.filename)}"
                f.save(str(folder / filename))
                return filename
        return ""

    idea_file = save_file("idea_file", IDEA_DIR)
    abstract_file = save_file("abstract_file", ABSTRACT_DIR)
    proto_file = save_file("prototype", PROTO_DIR)

    score = calculate_score(idea, abstract)

    projects = load_json(PROJECTS_FILE)

    proj = {
        "id": short_id(),
        "student_name": student_name or "N/A",
        "email": email or "N/A",
        "idea": idea,
        "abstract": abstract,
        "idea_file": idea_file,
        "abstract_file": abstract_file,
        "prototype": proto_file,
        "score": score,
        "department": dept["token"],
        "department_name": dept["name"],
        "submitted_at": now_iso(),
        "status": "Pending",
        "review_note": ""
    }

    projects.append(proj)
    projects_sorted = sorted(projects, key=lambda x: x["score"], reverse=True)

    for i, p in enumerate(projects_sorted):
        p["rank"] = i + 1

    save_json(PROJECTS_FILE, projects_sorted)

    return jsonify({"message": "submitted", "score": score, "project": proj})


# ---------------------- PROJECT LISTING ----------------------
@app.route("/judge/projects")
@require_role(["super_admin", "dept_admin"])
def judge_projects():
    u = request.user
    projects = load_json(PROJECTS_FILE)

    if u["role"] == "dept_admin" and u.get("dept") != "All":
        projects = [p for p in projects if p["department_name"].lower() == u["dept"].lower()]

    projects = sorted(projects, key=lambda x: x.get("score", 0), reverse=True)
    return jsonify({"projects": projects})


# ---------------------- GET PROJECT ----------------------
@app.route("/project/<pid>", methods=["GET"])
def get_project(pid):
    projects = load_json(PROJECTS_FILE)
    for p in projects:
        if p["id"] == pid:
            return jsonify({"project": p})
    return jsonify({"error": "not found"}), 404


# ---------------------- APPROVE / REJECT + EMAIL ----------------------
@app.route("/project/<pid>/status", methods=["POST"])
@require_role(["super_admin", "dept_admin"])
def update_status(pid):
    data = request.json or {}
    status = data.get("status")
    note = data.get("note", "")

    if status not in ["Selected", "Not Selected", "Pending"]:
        return jsonify({"error": "invalid status"}), 400

    projects = load_json(PROJECTS_FILE)

    for p in projects:
        if p["id"] == pid:

            # Dept admin cannot modify other departments (unless dept=All)
            user = request.user
            if user["role"] == "dept_admin" and user.get("dept") != "All":
                if p["department_name"].lower() != user["dept"].lower():
                    return jsonify({"error": "cannot modify other dept"}), 403

            p["status"] = status
            p["review_note"] = note
            save_json(PROJECTS_FILE, projects)

            to_email = p.get("email")
            email_sent = False

            if to_email and to_email != "N/A":

                if status == "Selected":
                    subject = "🎉 Your Hackathon Submission is SELECTED!"
                    body = f"""
                    <html>
                        <body>
                            <p>Hello <b>{p.get('student_name')}</b>,</p>
                            <p>Congratulations! Your project has been <b>SELECTED</b> 🎉</p>
                            <p><b>Comments:</b><br>{note}</p>
                            <br><p>Regards,<br>Hackathon Team</p>
                        </body>
                    </html>
                    """
                    email_sent = send_email(to_email, subject, body, html=True)

                elif status == "Not Selected":
                    subject = "Your Hackathon Submission Result"
                    body = f"""
                    Hello {p.get('student_name')},

                    Your submission status: {status}
                    
                    Comments:
                    {note}

                    Regards,
                    Hackathon Team
                    """
                    email_sent = send_email(to_email, subject, body)

            return jsonify({"message": "updated", "email_sent": email_sent})

    return jsonify({"error": "not found"}), 404


# ---------------------- FILE SERVING ----------------------
@app.route("/uploads/<folder>/<file>")
def serve_upload(folder, file):
    if folder not in ALLOWED_UPLOAD_FOLDERS:
        return jsonify({"error": "invalid folder"}), 400
    return send_from_directory(ALLOWED_UPLOAD_FOLDERS[folder], file)


# ---------------------- PROJECT DETAILS PAGE ----------------------
@app.route("/project-details.html")
def serve_project_details_page():
    return app.send_static_file("project-details.html")


# ============================================================
# RUN SERVER
# ============================================================
if __name__ == "__main__":
    app.run(debug=True, port=5000)
