import os
import sqlite3
from math import ceil
from flask import Flask, render_template, request, redirect, url_for, abort

app = Flask(__name__)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.sqlite")
PER_PAGE = 5
DEPARTMENTS = ["HR", "Engineering", "Finance", "Marketing", "Sales", "Support"]
SEED_SAMPLE_DATA = True  # set to False for an empty database

SAMPLE_EMPLOYEES = [
    ("Alice Johnson", "alice@example.com", "555-0101", "Engineering", "Backend Developer", 95000),
    ("Bob Smith", "bob@example.com", "555-0102", "Engineering", "Frontend Developer", 88000),
    ("Carol White", "carol@example.com", "555-0103", "HR", "HR Manager", 72000),
    ("David Brown", "david@example.com", "555-0104", "Finance", "Accountant", 65000),
    ("Eva Green", "eva@example.com", "555-0105", "Marketing", "Content Strategist", 58000),
    ("Frank Black", "frank@example.com", "555-0106", "Sales", "Sales Executive", 54000),
    ("Grace Lee", "grace@example.com", "555-0107", "Support", "Support Agent", 38000),
    ("Henry Adams", "henry@example.com", "555-0108", "Engineering", "DevOps Engineer", 105000),
    ("Irene Clark", "irene@example.com", "555-0109", "Sales", "Sales Manager", 82000),
    ("Jack Wilson", "jack@example.com", "555-0110", "Support", "Support Lead", 47000),
    ("Karen Young", "karen@example.com", "555-0111", "Finance", "Finance Director", 120000),
    ("Leo Martin", "leo@example.com", "555-0112", "Marketing", "SEO Specialist", 52000),
]

SALARY_BUCKETS = [
    ("Under 40k", 0, 40000),
    ("40k - 60k", 40000, 60000),
    ("60k - 80k", 60000, 80000),
    ("80k - 100k", 80000, 100000),
    ("100k+", 100000, float("inf")),
]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # Delete the database if it exists, then regenerate it
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = get_db()
    conn.execute(
        """
        CREATE TABLE employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            department TEXT NOT NULL,
            position TEXT NOT NULL,
            salary REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    if SEED_SAMPLE_DATA:
        conn.executemany(
            """
            INSERT INTO employees (name, email, phone, department, position, salary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SAMPLE_EMPLOYEES,
        )
    conn.commit()
    conn.close()


def read_form():
    """Read and validate employee form data. Returns a tuple or None if invalid."""
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    phone = request.form.get("phone", "").strip()
    department = request.form.get("department", "").strip()
    position = request.form.get("position", "").strip()
    salary = request.form.get("salary", "").strip()

    try:
        salary = float(salary)
    except ValueError:
        return None

    if name and email and department in DEPARTMENTS and position and salary >= 0:
        return (name, email, phone, department, position, salary)
    return None


def current_filters():
    """Current search/filter/page values from the query string."""
    return {
        "q": request.args.get("q", "").strip(),
        "department": request.args.get("department", "").strip(),
        "page": request.args.get("page", 1, type=int),
    }


def fetch_page(conn, q, department, page):
    """Return (employees, page, total_pages, total_count) for the filters."""
    where, params = [], []

    if q:
        where.append("(name LIKE ? OR email LIKE ? OR position LIKE ?)")
        like = f"%{q}%"
        params += [like, like, like]
    if department:
        where.append("department = ?")
        params.append(department)

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""

    total = conn.execute(
        f"SELECT COUNT(*) FROM employees {where_sql}", params
    ).fetchone()[0]

    total_pages = max(ceil(total / PER_PAGE), 1)
    page = min(max(page, 1), total_pages)
    offset = (page - 1) * PER_PAGE

    employees = conn.execute(
        f"SELECT * FROM employees {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [PER_PAGE, offset],
    ).fetchall()

    return employees, page, total_pages, total


def render_index(employee=None):
    f = current_filters()
    conn = get_db()
    employees, page, total_pages, total = fetch_page(
        conn, f["q"], f["department"], f["page"]
    )
    conn.close()
    return render_template(
        "index.html",
        employees=employees,
        employee=employee,
        departments=DEPARTMENTS,
        q=f["q"],
        department=f["department"],
        page=page,
        total_pages=total_pages,
        total=total,
    )


# ---------- READ (search + filter + pagination) ----------
@app.route("/")
def index():
    return render_index()


# ---------- DASHBOARD (analytics) ----------
@app.route("/dashboard")
def dashboard():
    conn = get_db()

    stats = conn.execute(
        """
        SELECT COUNT(*) AS total,
               COALESCE(AVG(salary), 0) AS avg_salary,
               COALESCE(SUM(salary), 0) AS payroll,
               COALESCE(MAX(salary), 0) AS top_salary
        FROM employees
        """
    ).fetchone()

    dept_rows = conn.execute(
        """
        SELECT department, COUNT(*) AS headcount, AVG(salary) AS avg_salary
        FROM employees
        GROUP BY department
        ORDER BY department
        """
    ).fetchall()

    salaries = [r["salary"] for r in conn.execute("SELECT salary FROM employees")]
    conn.close()

    # Count employees in each salary range
    bucket_labels = [b[0] for b in SALARY_BUCKETS]
    bucket_counts = [
        sum(1 for s in salaries if low <= s < high) for _, low, high in SALARY_BUCKETS
    ]

    return render_template(
        "dashboard.html",
        stats=stats,
        dept_labels=[r["department"] for r in dept_rows],
        dept_headcount=[r["headcount"] for r in dept_rows],
        dept_avg_salary=[round(r["avg_salary"], 2) for r in dept_rows],
        bucket_labels=bucket_labels,
        bucket_counts=bucket_counts,
    )


# ---------- CREATE ----------
@app.route("/add", methods=["POST"])
def add():
    data = read_form()
    if data:
        conn = get_db()
        conn.execute(
            """
            INSERT INTO employees (name, email, phone, department, position, salary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            data,
        )
        conn.commit()
        conn.close()
    return redirect(url_for("index"))


# ---------- UPDATE ----------
@app.route("/edit/<int:employee_id>", methods=["GET", "POST"])
def edit(employee_id):
    conn = get_db()
    employee = conn.execute(
        "SELECT * FROM employees WHERE id = ?", (employee_id,)
    ).fetchone()
    conn.close()

    if employee is None:
        abort(404)

    if request.method == "POST":
        data = read_form()
        if data:
            conn = get_db()
            conn.execute(
                """
                UPDATE employees
                SET name = ?, email = ?, phone = ?, department = ?, position = ?, salary = ?
                WHERE id = ?
                """,
                data + (employee_id,),
            )
            conn.commit()
            conn.close()
        # Return to the same search/filter/page the user was on
        f = current_filters()
        return redirect(
            url_for("index", q=f["q"], department=f["department"], page=f["page"])
        )

    return render_index(employee=employee)


# ---------- DELETE ----------
@app.route("/delete/<int:employee_id>", methods=["POST"])
def delete(employee_id):
    conn = get_db()
    conn.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
    conn.commit()
    conn.close()
    f = current_filters()
    return redirect(
        url_for("index", q=f["q"], department=f["department"], page=f["page"])
    )


if __name__ == "__main__":
    init_db()
    # use_reloader=False prevents init_db from running twice (which would wipe the DB again)
    app.run(debug=True, use_reloader=False)