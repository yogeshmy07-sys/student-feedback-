import csv, io, secrets, sqlite3
from functools import wraps
from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

CATEGORIES = {
    "teacher": ["Teaching Quality", "Communication Skills", "Subject Knowledge", "Student Support"],
    "course": ["Course Content", "Classroom Environment"],
    "infrastructure": ["Infrastructure and Facilities", "Laboratory Facilities", "Classroom Environment"],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','student')));
CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS students(id INTEGER PRIMARY KEY,
  user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL, roll_no TEXT UNIQUE NOT NULL,
  department_id INTEGER NOT NULL REFERENCES departments(id), semester INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS teachers(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL, subject TEXT NOT NULL,
  department_id INTEGER NOT NULL REFERENCES departments(id));
CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  department_id INTEGER NOT NULL REFERENCES departments(id),
  teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL);
CREATE TABLE IF NOT EXISTS feedback_forms(id INTEGER PRIMARY KEY, title TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('teacher','course','infrastructure')),
  teacher_id INTEGER REFERENCES teachers(id) ON DELETE CASCADE,
  course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
  is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS feedback_questions(id INTEGER PRIMARY KEY,
  form_id INTEGER NOT NULL REFERENCES feedback_forms(id) ON DELETE CASCADE, category TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback_responses(id INTEGER PRIMARY KEY,
  form_id INTEGER NOT NULL REFERENCES feedback_forms(id) ON DELETE CASCADE,
  student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  anonymous INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(form_id, student_id));
CREATE TABLE IF NOT EXISTS feedback_answers(id INTEGER PRIMARY KEY,
  response_id INTEGER NOT NULL REFERENCES feedback_responses(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL REFERENCES feedback_questions(id) ON DELETE CASCADE,
  rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), comment TEXT, suggestion TEXT);
"""


def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.pop("db").close()


def q(sql, args=()):
    return db().execute(sql, args).fetchall()


def one(sql, args=()):
    return db().execute(sql, args).fetchone()


def run(sql, args=()):
    return db().execute(sql, args).lastrowid


def add_user(email, password, role):
    return run("INSERT INTO users(email,password,role) VALUES(?,?,?)",
               (email.lower(), generate_password_hash(password), role))


def add_questions(form_id, kind):
    for c in CATEGORIES[kind]:
        run("INSERT INTO feedback_questions(form_id,category) VALUES(?,?)", (form_id, c))


def init_db():
    db().executescript(SCHEMA)
    if one("SELECT 1 FROM users"):
        return
    with db():
        add_user("admin@college.edu", "Admin@123", "admin")
        for d in ("Computer Science", "Electronics"):
            run("INSERT INTO departments(name) VALUES(?)", (d,))
        for t in (("Dr. Priya Raman", "priya@college.edu", "Database Systems", 1),
                  ("Mr. Arun Kumar", "arun@college.edu", "Digital Electronics", 2)):
            run("INSERT INTO teachers(name,email,subject,department_id) VALUES(?,?,?,?)", t)
        run("INSERT INTO courses(name,department_id,teacher_id) VALUES('DBMS',1,1)")
        for i, (name, mail, roll, dept) in enumerate((
                ("Kavin S", "kavin@college.edu", "CS001", 1),
                ("Divya M", "divya@college.edu", "EC001", 2))):
            uid = add_user(mail, "Student@123", "student")
            run("INSERT INTO students(user_id,name,roll_no,department_id,semester) VALUES(?,?,?,?,5)",
                (uid, name, roll, dept))
        for title, kind, tid, cid in (("Teacher feedback: Dr. Priya", "teacher", 1, None),
                                      ("Teacher feedback: Mr. Arun", "teacher", 2, None),
                                      ("Course feedback: DBMS", "course", None, 1),
                                      ("Campus infrastructure", "infrastructure", None, None)):
            fid = run("INSERT INTO feedback_forms(title,kind,teacher_id,course_id) VALUES(?,?,?,?)",
                      (title, kind, tid, cid))
            add_questions(fid, kind)
        for form, student, rating in ((1, 1, 5), (2, 2, 4)):
            rid = run("INSERT INTO feedback_responses(form_id,student_id) VALUES(?,?)", (form, student))
            for x in q("SELECT id FROM feedback_questions WHERE form_id=?", (form,)):
                run("INSERT INTO feedback_answers(response_id,question_id,rating,comment) VALUES(?,?,?,?)",
                    (rid, x["id"], rating, "Sample comment"))


# ---------- security ----------
@app.before_request
def csrf_check():
    if request.method == "POST" and (not session.get("csrf")
                                     or request.form.get("csrf") != session["csrf"]):
        abort(400, "Your session expired. Reload the page and try again.")


@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf": session["csrf"]}


def role_required(role):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = one("SELECT * FROM users WHERE id=?", (session.get("user_id"),))
            if not user:
                session.clear()
                flash("Please log in first.", "warning")
                return redirect(url_for("login"))
            if user["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def student():
    return one("""SELECT s.*, u.email, d.name department FROM students s JOIN users u ON u.id=s.user_id
                  JOIN departments d ON d.id=s.department_id WHERE u.id=?""", (session["user_id"],))


# ---------- authentication ----------
@app.route("/")
def index():
    if session.get("role"):
        return redirect(url_for(session["role"] + "_dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    role = "admin" if request.values.get("role") == "admin" else "student"
    if request.method == "POST":
        user = one("SELECT * FROM users WHERE email=? AND role=?",
                   (request.form.get("email", "").strip().lower(), role))
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            session.clear()
            session.update(user_id=user["id"], role=role)
            flash("Logged in successfully.", "success")
            return redirect(url_for("index"))
        flash("Wrong email or password for this login type.", "danger")
    return render_template("login.html", role=role)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        if save_student(None):
            flash("Account created. You can log in now.", "success")
            return redirect(url_for("login"))
    return render_template("register.html", departments=q("SELECT * FROM departments"))


def save_student(sid):
    """Create (sid=None) or update a student from the submitted form."""
    f = {k: v.strip() for k, v in request.form.items()}
    password = request.form.get("password", "")
    if not all(f.get(k) for k in ("name", "email", "roll_no", "department_id", "semester")):
        flash("Fill in all the required fields.", "danger")
    elif "@" not in f["email"] or f["semester"] not in "12345678" or len(f["semester"]) != 1:
        flash("Enter a valid email and a semester from 1 to 8.", "danger")
    elif (password or not sid) and len(password) < 8:
        flash("Password needs at least 8 characters.", "danger")
    else:
        values = (f["name"], f["roll_no"], f["department_id"], f["semester"])
        try:
            with db():
                if sid:
                    uid = one("SELECT user_id FROM students WHERE id=?", (sid,))["user_id"]
                    run("UPDATE users SET email=? WHERE id=?", (f["email"].lower(), uid))
                    if password:
                        run("UPDATE users SET password=? WHERE id=?", (generate_password_hash(password), uid))
                    run("UPDATE students SET name=?,roll_no=?,department_id=?,semester=? WHERE id=?",
                        values + (sid,))
                else:
                    uid = add_user(f["email"], password, "student")
                    run("INSERT INTO students(name,roll_no,department_id,semester,user_id) VALUES(?,?,?,?,?)",
                        values + (uid,))
            return True
        except sqlite3.IntegrityError:
            flash("That email or roll number is already registered.", "danger")
    return False


# ---------- student pages ----------
def forms_for(sid):
    return q("""SELECT f.*, r.id response_id, r.created_at, r.anonymous FROM feedback_forms f
                LEFT JOIN feedback_responses r ON r.form_id=f.id AND r.student_id=?
                WHERE f.is_active=1 OR r.id IS NOT NULL ORDER BY f.id DESC""", (sid,))


@app.route("/student")
@role_required("student")
def student_dashboard():
    s = student()
    return render_template("student_dashboard.html", s=s, forms=forms_for(s["id"]))


@app.route("/history")
@role_required("student")
def history():
    s = student()
    answers = q("""SELECT f.title, r.created_at, r.anonymous, qn.category, a.rating, a.comment, a.suggestion
                   FROM feedback_answers a JOIN feedback_responses r ON r.id=a.response_id
                   JOIN feedback_forms f ON f.id=r.form_id JOIN feedback_questions qn ON qn.id=a.question_id
                   WHERE r.student_id=? ORDER BY r.id DESC, qn.id""", (s["id"],))
    return render_template("feedback_history.html", rows=answers)


@app.route("/feedback/<int:fid>", methods=["GET", "POST"])
@role_required("student")
def feedback(fid):
    s = student()
    form = one("SELECT * FROM feedback_forms WHERE id=? AND is_active=1", (fid,)) or abort(404)
    if one("SELECT 1 FROM feedback_responses WHERE form_id=? AND student_id=?", (fid, s["id"])):
        flash("You have already submitted this form.", "warning")
        return redirect(url_for("student_dashboard"))
    questions = q("SELECT * FROM feedback_questions WHERE form_id=?", (fid,))
    if request.method == "POST":
        ratings = [request.form.get(f"rating_{x['id']}", "") for x in questions]
        if any(r not in ("1", "2", "3", "4", "5") for r in ratings):
            flash("Give a star rating for every category.", "danger")
        else:
            try:
                with db():
                    rid = run("INSERT INTO feedback_responses(form_id,student_id,anonymous) VALUES(?,?,?)",
                              (fid, s["id"], 1 if request.form.get("anonymous") else 0))
                    for x, rating in zip(questions, ratings):
                        run("""INSERT INTO feedback_answers(response_id,question_id,rating,comment,suggestion)
                               VALUES(?,?,?,?,?)""",
                            (rid, x["id"], rating,
                             request.form.get(f"comment_{x['id']}", "").strip()[:1000],
                             request.form.get(f"suggestion_{x['id']}", "").strip()[:1000]))
                flash("Feedback submitted. Thank you!", "success")
            except sqlite3.IntegrityError:
                flash("You have already submitted this form.", "warning")
            return redirect(url_for("student_dashboard"))
    return render_template("feedback_form.html", form=form, questions=questions)


@app.route("/profile", methods=["GET", "POST"])
@role_required("student")
def profile():
    s = student()
    if request.method == "POST" and save_student(s["id"]):
        flash("Profile updated.", "success")
        return redirect(url_for("profile"))
    return render_template("profile.html", s=s, departments=q("SELECT * FROM departments"))


# ---------- admin: management ----------
# field = (column, label, input type, options query)
DEPT = ("department_id", "Department", "select", "SELECT id, name FROM departments")
ENTITIES = {
    "students": [("name", "Name", "text", None), ("email", "Email", "email", None),
                 ("password", "Password (blank keeps old)", "password", None),
                 ("roll_no", "Roll number", "text", None), DEPT, ("semester", "Semester", "number", None)],
    "teachers": [("name", "Name", "text", None), ("email", "Email", "email", None),
                 ("subject", "Subject", "text", None), DEPT],
    "departments": [("name", "Department name", "text", None)],
    "courses": [("name", "Course name", "text", None), DEPT,
                ("teacher_id", "Teacher", "select", "SELECT id, name FROM teachers")],
    "feedback_forms": [("title", "Form title", "text", None),
                       ("kind", "Type", "select", "SELECT column1 id, column1 name FROM "
                        "(VALUES('teacher'),('course'),('infrastructure'))"),
                       ("teacher_id", "Teacher (teacher forms)", "select", "SELECT id, name FROM teachers"),
                       ("course_id", "Course (course forms)", "select", "SELECT id, name FROM courses"),
                       ("is_active", "Status", "select", "SELECT 1 id,'Open' name UNION SELECT 0,'Closed'")],
}
OPTIONAL = {"teacher_id", "course_id"}
PAGES = {"students": "manage_students.html", "teachers": "manage_teachers.html",
         "courses": "manage_courses.html"}


def save_row(table, rid):
    cols = [f[0] for f in ENTITIES[table]]
    data = {c: request.form.get(c, "").strip() or None for c in cols}
    if any(data[c] is None and c not in OPTIONAL for c in cols):
        flash("Fill in all the required fields.", "danger")
        return False
    if table == "feedback_forms":
        kind = data["kind"]
        if kind not in CATEGORIES or (kind != "infrastructure" and not data[kind + "_id"]):
            flash("Choose the teacher or course this form is about.", "danger")
            return False
        for other in ("teacher", "course"):
            if other != kind:
                data[other + "_id"] = None
        old = one("SELECT * FROM feedback_forms WHERE id=?", (rid,))
        if old and one("SELECT 1 FROM feedback_responses WHERE form_id=?", (rid,)) and any(
                str(old[c] or "") != str(data[c] or "") for c in ("kind", "teacher_id", "course_id")):
            flash("This form has responses, so its type and subject are locked.", "danger")
            return False
    try:
        with db():
            if rid:
                run(f"UPDATE {table} SET {','.join(c + '=?' for c in cols)} WHERE id=?",
                    [data[c] for c in cols] + [rid])
                if table == "feedback_forms" and old["kind"] != data["kind"]:
                    run("DELETE FROM feedback_questions WHERE form_id=?", (rid,))
                    add_questions(rid, data["kind"])
            else:
                new = run(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                          [data[c] for c in cols])
                if table == "feedback_forms":
                    add_questions(new, data["kind"])
        return True
    except sqlite3.IntegrityError:
        flash("Could not save: that value is already used or invalid.", "danger")
        return False


@app.route("/admin/manage/<page>", methods=["GET", "POST"])
@role_required("admin")
def manage(page):
    if page not in PAGES:
        abort(404)
    tables = ["departments", "courses", "feedback_forms"] if page == "courses" else [page]
    if request.method == "POST":
        table, rid = request.form.get("table"), request.form.get("id", type=int)
        if table not in tables:
            abort(400)
        if rid and not one(f"SELECT 1 FROM {table} WHERE id=?", (rid,)):
            abort(404)
        if request.form.get("action") == "delete":
            try:
                with db():
                    if table == "students":
                        run("DELETE FROM users WHERE id=(SELECT user_id FROM students WHERE id=?)", (rid,))
                    else:
                        run(f"DELETE FROM {table} WHERE id=?", (rid,))
                flash("Deleted.", "success")
            except sqlite3.IntegrityError:
                flash("Cannot delete: other records still use it.", "danger")
        elif save_student(rid) if table == "students" else save_row(table, rid):
            flash("Saved.", "success")
        else:
            return redirect(url_for("manage", page=page, table=table, edit=rid))
        return redirect(url_for("manage", page=page))

    search = request.args.get("q", "").strip().lower()
    sections = []
    for table in tables:
        sql = f"SELECT * FROM {table}"
        if table == "students":
            sql = "SELECT s.*, u.email FROM students s JOIN users u ON u.id=s.user_id"
        rows = [dict(r) for r in q(sql)]
        fields = ENTITIES[table]
        options = {f[0]: {r["id"]: r["name"] for r in q(f[3])} for f in fields if f[3]}
        edit = None
        if request.args.get("table", tables[0]) == table:
            edit = next((r for r in rows if r["id"] == request.args.get("edit", type=int)), None)
        if search:
            rows = [r for r in rows if search in " ".join(
                str(options.get(f[0], {}).get(r.get(f[0]), r.get(f[0]))) for f in fields).lower()]
        sections.append({"table": table, "title": table.replace("_", " ").capitalize(),
                         "fields": fields, "options": options, "rows": rows, "edit": edit})
    return render_template(PAGES[page], sections=sections, search=search)


# ---------- admin: analytics and reports ----------
JOINS = """FROM feedback_answers a JOIN feedback_responses r ON r.id=a.response_id
 JOIN feedback_forms f ON f.id=r.form_id JOIN feedback_questions qn ON qn.id=a.question_id
 JOIN students s ON s.id=r.student_id JOIN departments d ON d.id=s.department_id
 LEFT JOIN teachers t ON t.id=f.teacher_id"""


@app.route("/admin")
@role_required("admin")
def admin_dashboard():
    recent = q(f"""SELECT f.title, r.created_at, ROUND(AVG(a.rating),1) rating,
        CASE WHEN r.anonymous THEN 'Anonymous' ELSE s.name END name
        {JOINS} GROUP BY r.id ORDER BY r.id DESC LIMIT 5""")
    return render_template("admin_dashboard.html", recent=recent)


@app.route("/admin/api/stats")
@role_required("admin")
def stats():
    def series(sql):
        rows = q(sql)
        return {"labels": [r[0] for r in rows], "values": [r[1] for r in rows]}
    return jsonify(
        students=one("SELECT COUNT(*) FROM students")[0],
        teachers=one("SELECT COUNT(*) FROM teachers")[0],
        feedback=one("SELECT COUNT(*) FROM feedback_responses")[0],
        average=one("SELECT ROUND(COALESCE(AVG(rating),0),2) FROM feedback_answers")[0],
        teacher=series(f"SELECT t.name, ROUND(AVG(a.rating),2) {JOINS} WHERE t.id IS NOT NULL GROUP BY t.id"),
        department=series(f"SELECT d.name, COUNT(DISTINCT r.id) {JOINS} GROUP BY d.id"),
        monthly=series("""SELECT strftime('%Y-%m', created_at) m, COUNT(*) FROM feedback_responses
                          GROUP BY m ORDER BY m"""))


def report_rows():
    where, args = ["1=1"], []
    name = "CASE WHEN r.anonymous THEN 'Anonymous' ELSE s.name END"
    if text := request.args.get("q", "").strip():
        where.append(f"(f.title LIKE ? OR qn.category LIKE ? OR a.comment LIKE ? "
                     f"OR a.suggestion LIKE ? OR {name} LIKE ?)")
        args += [f"%{text}%"] * 5
    for key, col in (("teacher", "f.teacher_id"), ("kind", "f.kind")):
        if value := request.args.get(key):
            where.append(f"{col}=?")
            args.append(value)
    return q(f"""SELECT r.created_at date, f.title form, f.kind type, t.name teacher, {name} student,
        qn.category, a.rating, a.comment, a.suggestion {JOINS}
        WHERE {' AND '.join(where)} ORDER BY r.id DESC, qn.id""", args)


@app.route("/admin/reports")
@role_required("admin")
def reports():
    rows = report_rows()
    groups = {}
    for r in rows:
        groups.setdefault(r["category"], []).append(r["rating"])
    summary = {k: round(sum(v) / len(v), 2) for k, v in groups.items()}
    average = round(sum(r["rating"] for r in rows) / len(rows), 2) if rows else 0
    return render_template("feedback_reports.html", rows=rows, summary=summary, average=average,
                           teachers=q("SELECT id,name FROM teachers"), kinds=CATEGORIES)


@app.route("/admin/reports/export")
@role_required("admin")
def export():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Date (UTC)", "Form", "Type", "Teacher", "Student", "Category",
                     "Rating", "Comment", "Suggestion"])
    for row in report_rows():
        # stop spreadsheet programs running user text as a formula
        writer.writerow(["'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v
                         for v in row])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=feedback_report.csv"})


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True)
