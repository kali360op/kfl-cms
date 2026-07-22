from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import mimetypes
import os
import secrets
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree


BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
PRIMARY_DB_PATH = DATABASE_DIR / "kfl_cms.db"
FALLBACK_DB_PATH = Path(tempfile.gettempdir()) / "kfl_cms" / "kfl_cms.db"
DB_PATH = Path(os.environ.get("KFL_CMS_DB", PRIMARY_DB_PATH))
SCHEMA_PATH = DATABASE_DIR / "schema.sql"
TEMPLATE_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
SESSION_COOKIE = "kfl_cms_session"
SESSIONS: dict[str, int] = {}
INFINITE_VALID_TO = "9999-12-31"
DEFAULT_PASSWORD = "Welcome@123"


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_dict(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row else None


def rows_list(rows: list[sqlite3.Row]) -> list[dict]:
    return [dict(row) for row in rows]


def init_db() -> None:
    global DB_PATH

    candidates = [DB_PATH]
    if DB_PATH != FALLBACK_DB_PATH:
        candidates.append(FALLBACK_DB_PATH)

    last_error: Exception | None = None
    for candidate in candidates:
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            DB_PATH = candidate
            with get_db() as conn:
                conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
                ensure_schema(conn)
                migrate_role_master_plain_unique(conn)
                close_duplicate_active_roles(conn)
                ensure_role_unique_index(conn)
                seed_defaults(conn)
            if candidate == FALLBACK_DB_PATH and candidate != PRIMARY_DB_PATH:
                print(f"Using fallback SQLite database at {candidate}")
            return
        except sqlite3.OperationalError as exc:
            last_error = exc

    raise RuntimeError(f"Unable to initialize CMS database: {last_error}") from last_error


def ensure_schema(conn: sqlite3.Connection) -> None:
    audit_columns = {
        "used_flag": "INTEGER NOT NULL DEFAULT 0",
        "valid_from": "TEXT NOT NULL DEFAULT '1900-01-01'",
        "valid_to": f"TEXT NOT NULL DEFAULT '{INFINITE_VALID_TO}'",
        "created_by": "TEXT NOT NULL DEFAULT 'system'",
        "modified_by": "TEXT",
        "modified_at": "TEXT",
    }
    for table_name in ("role_master", "department_master", "designation_master"):
        existing = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        }
        for column_name, definition in audit_columns.items():
            if column_name not in existing:
                conn.execute(
                    f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
                )

    ensure_columns(
        conn,
        "role_master",
        {
            "can_create_masters": "INTEGER NOT NULL DEFAULT 0",
            "can_update_masters": "INTEGER NOT NULL DEFAULT 0",
            "can_view_masters": "INTEGER NOT NULL DEFAULT 0",
            "can_reset_own_password": "INTEGER NOT NULL DEFAULT 0",
        },
    )

    ensure_columns(
        conn,
        "employee_master",
        {
            "gender": "TEXT",
        },
    )
    ensure_columns(
        conn,
        "complaint_master",
        {
            "hod_user_id": "INTEGER",
            "technical_user_id": "INTEGER",
            "supervisor_user_id": "INTEGER",
            "assigned_by_user_id": "INTEGER",
            "assigned_at": "TEXT",
            "target_date": "TEXT",
            "hod_remarks": "TEXT",
            "technical_review": "TEXT",
            "supervisor_review": "TEXT",
        },
    )
    conn.execute(
        """
        UPDATE complaint_master
        SET technical_user_id = COALESCE(technical_user_id, assigned_to_user_id)
        WHERE assigned_to_user_id IS NOT NULL
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_complaint_hod ON complaint_master(hod_user_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_complaint_technical ON complaint_master(technical_user_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_complaint_supervisor ON complaint_master(supervisor_user_id)"
    )


def ensure_columns(
    conn: sqlite3.Connection,
    table_name: str,
    columns: dict[str, str],
) -> None:
    existing = {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    for column_name, definition in columns.items():
        if column_name not in existing:
            conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def migrate_role_master_plain_unique(conn: sqlite3.Connection) -> None:
    table = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'role_master'"
    ).fetchone()
    if not table or "ROLE_CODE TEXT NOT NULL UNIQUE" not in table["sql"].upper():
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN")
    try:
        conn.execute("DROP TABLE IF EXISTS role_master_new")
        conn.execute(
            """
            CREATE TABLE role_master_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role_code TEXT NOT NULL,
                role_name TEXT NOT NULL,
                priority INTEGER NOT NULL DEFAULT 99,
                can_manage_users INTEGER NOT NULL DEFAULT 0,
                can_manage_masters INTEGER NOT NULL DEFAULT 0,
                can_create_masters INTEGER NOT NULL DEFAULT 0,
                can_update_masters INTEGER NOT NULL DEFAULT 0,
                can_view_masters INTEGER NOT NULL DEFAULT 0,
                can_reset_own_password INTEGER NOT NULL DEFAULT 0,
                can_manage_complaints INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                used_flag INTEGER NOT NULL DEFAULT 0,
                valid_from TEXT NOT NULL DEFAULT '1900-01-01',
                valid_to TEXT NOT NULL DEFAULT '9999-12-31',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                created_by TEXT NOT NULL DEFAULT 'system',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                modified_by TEXT,
                modified_at TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO role_master_new
                (id, role_code, role_name, priority, can_manage_users,
                 can_manage_masters, can_create_masters, can_update_masters,
                 can_view_masters, can_reset_own_password, can_manage_complaints,
                 is_active, used_flag, valid_from, valid_to, created_at,
                 created_by, updated_at, modified_by, modified_at)
            SELECT id, role_code, role_name, priority, can_manage_users,
                   can_manage_masters, 0, 0,
                   0, 0, can_manage_complaints, is_active, used_flag,
                   valid_from, valid_to, created_at, created_by, updated_at,
                   modified_by, modified_at
            FROM role_master
            """
        )
        conn.execute("DROP TABLE role_master")
        conn.execute("ALTER TABLE role_master_new RENAME TO role_master")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def refresh_master_usage(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        UPDATE role_master
        SET used_flag = CASE
            WHEN EXISTS (
                SELECT 1 FROM user_master u WHERE u.role_id = role_master.id
            )
            THEN 1 ELSE 0 END
        """
    )
    conn.execute(
        """
        UPDATE department_master
        SET used_flag = CASE
            WHEN EXISTS (
                SELECT 1 FROM employee_master e WHERE e.department_id = department_master.id
            )
            OR EXISTS (
                SELECT 1 FROM complaint_master c WHERE c.department_id = department_master.id
            )
            THEN 1 ELSE 0 END
        """
    )
    conn.execute(
        """
        UPDATE designation_master
        SET used_flag = CASE
            WHEN EXISTS (
                SELECT 1 FROM employee_master e WHERE e.designation_id = designation_master.id
            )
            THEN 1 ELSE 0 END
        """
    )


def close_duplicate_active_roles(conn: sqlite3.Connection) -> None:
    role_codes = conn.execute(
        """
        SELECT UPPER(role_code) AS role_code
        FROM role_master
        WHERE is_active = 1
        GROUP BY UPPER(role_code)
        HAVING COUNT(*) > 1
        """
    ).fetchall()

    for row in role_codes:
        roles = conn.execute(
            """
            SELECT r.id,
                   EXISTS (
                       SELECT 1 FROM user_master u
                       WHERE u.role_id = r.id AND u.is_active = 1
                   ) AS is_used
            FROM role_master r
            WHERE UPPER(r.role_code) = ? AND r.is_active = 1
            ORDER BY is_used DESC, r.id
            """,
            (row["role_code"],),
        ).fetchall()
        keep_id = roles[0]["id"]
        duplicate_ids = [role["id"] for role in roles if role["id"] != keep_id]
        for duplicate_id in duplicate_ids:
            conn.execute(
                """
                UPDATE role_master
                SET is_active = 0, valid_to = CURRENT_TIMESTAMP,
                    updated_at = CURRENT_TIMESTAMP, modified_by = 'system',
                    modified_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (duplicate_id,),
            )


def ensure_role_unique_index(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_role_master_active_code
        ON role_master(role_code COLLATE NOCASE)
        WHERE is_active = 1
        """
    )


def seed_defaults(conn: sqlite3.Connection) -> None:
    roles = [
        ("A", "Administrator", 1, 1, 1, 1),
        ("AD", "Admin", 2, 1, 1, 1),
        ("S", "Supervisor", 3, 0, 0, 1),
        ("U", "General User", 4, 0, 0, 1),
        ("HOD", "Head of Department", 5, 0, 0, 1),
        ("TECH", "Technical Person", 6, 0, 0, 1),
        ("SUP", "Work Supervisor", 7, 0, 0, 1),
        ("USER", "Complaint User", 8, 0, 0, 1),
    ]
    for role in roles:
        if not conn.execute(
            "SELECT 1 FROM role_master WHERE UPPER(role_code) = UPPER(?)",
            (role[0],),
        ).fetchone():
            conn.execute(
                """
                INSERT INTO role_master
                    (role_code, role_name, priority, can_manage_users,
                     can_manage_masters, can_manage_complaints, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (*role, "system"),
            )

    departments = [
        ("IT", "Information Technology", "System support and application administration"),
        ("PERSONAL", "Personnel", "Employee services and personal support"),
        ("ELECTRICAL", "Electrical", "Electrical systems and maintenance"),
        ("CIVIL", "Civil", "Civil works and building maintenance"),
        ("FIRE & SAFETY", "Fire & Safety", "Fire safety and emergency systems"),
        ("HORTICULTURE", "Horticulture", "Landscape and gardening services"),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO department_master (dept_code, dept_name, description)
        VALUES (?, ?, ?)
        """,
        departments,
    )

    designations = [
        ("M01", "Manager", "M1"),
        ("M02", "Supervisor", "S1"),
        ("M03", "Officer", "O1"),
        ("M04", "Engineer", "E1"),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO designation_master (designation_code, designation_name, grade)
        VALUES (?, ?, ?)
        """,
        designations,
    )

    admin_department_id = conn.execute(
        "SELECT id FROM department_master WHERE dept_code = 'IT'"
    ).fetchone()["id"]
    admin_designation_id = conn.execute(
        "SELECT id FROM designation_master WHERE designation_code = 'M01'"
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT OR IGNORE INTO employee_master
            (employee_code, employee_name, department_id, designation_id, email, phone)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "KFL001",
            "System Administrator",
            admin_department_id,
            admin_designation_id,
            "admin@kfl.local",
            "9999999999",
        ),
    )

    admin_employee_id = conn.execute(
        "SELECT id FROM employee_master WHERE employee_code = 'KFL001'"
    ).fetchone()["id"]
    administrator_role_id = conn.execute(
        "SELECT id FROM role_master WHERE role_code = 'A'"
    ).fetchone()["id"]
    conn.execute(
        """
        INSERT OR IGNORE INTO user_master
            (user_id, password_hash, employee_id, role_id, full_name, email, phone)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "admin",
            hash_password("admin123"),
            admin_employee_id,
            administrator_role_id,
            "System Administrator",
            "admin@kfl.local",
            "9999999999",
        ),
    )

    def active_role_id(role_code: str) -> int | None:
        row = conn.execute(
            """
            SELECT id FROM role_master
            WHERE UPPER(role_code) = UPPER(?) AND is_active = 1
            ORDER BY id DESC
            LIMIT 1
            """,
            (role_code,),
        ).fetchone()
        return row["id"] if row else None

    def seed_employee_user(
        employee_code: str,
        employee_name: str,
        user_id: str,
        password: str,
        role_code: str,
        department_id: int,
        designation_id: int,
        email: str,
    ) -> None:
        role_id = active_role_id(role_code)
        if not role_id:
            return
        conn.execute(
            """
            INSERT OR IGNORE INTO employee_master
                (employee_code, employee_name, gender, department_id, designation_id, email, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                employee_code,
                employee_name,
                "Not Specified",
                department_id,
                designation_id,
                email,
                "9999999999",
            ),
        )
        employee_id = conn.execute(
            "SELECT id FROM employee_master WHERE employee_code = ?",
            (employee_code,),
        ).fetchone()["id"]
        conn.execute(
            """
            INSERT OR IGNORE INTO user_master
                (user_id, password_hash, employee_id, role_id, full_name, email, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                hash_password(password),
                employee_id,
                role_id,
                employee_name,
                email,
                "9999999999",
            ),
        )

    supervisor_designation_id = conn.execute(
        "SELECT id FROM designation_master WHERE designation_code = 'M02'"
    ).fetchone()["id"]
    engineer_designation_id = conn.execute(
        "SELECT id FROM designation_master WHERE designation_code = 'M04'"
    ).fetchone()["id"]
    officer_designation_id = conn.execute(
        "SELECT id FROM designation_master WHERE designation_code = 'M03'"
    ).fetchone()["id"]
    personnel_department_id = conn.execute(
        "SELECT id FROM department_master WHERE dept_code = 'PERSONAL'"
    ).fetchone()["id"]

    seed_employee_user(
        "KFLHOD",
        "IT HOD",
        "hod",
        "hod123",
        "HOD",
        admin_department_id,
        admin_designation_id,
        "hod@kfl.local",
    )
    seed_employee_user(
        "KFLTECH",
        "Technical Person",
        "tech",
        "tech123",
        "TECH",
        admin_department_id,
        engineer_designation_id,
        "tech@kfl.local",
    )
    seed_employee_user(
        "KFLSUP",
        "Work Supervisor",
        "supervisor",
        "sup123",
        "SUP",
        admin_department_id,
        supervisor_designation_id,
        "supervisor@kfl.local",
    )
    seed_employee_user(
        "KFLUSER",
        "Complaint User",
        "user",
        "user123",
        "USER",
        personnel_department_id,
        officer_designation_id,
        "user@kfl.local",
    )

    admin_user_id = conn.execute(
        "SELECT id FROM user_master WHERE user_id = 'admin'"
    ).fetchone()["id"]
    demo_user = conn.execute(
        "SELECT id FROM user_master WHERE user_id = 'user'"
    ).fetchone()
    demo_hod = conn.execute(
        "SELECT id FROM user_master WHERE user_id = 'hod'"
    ).fetchone()
    existing_complaint = conn.execute("SELECT id FROM complaint_master LIMIT 1").fetchone()
    if not existing_complaint:
        conn.execute(
            """
            INSERT INTO complaint_master
                (complaint_no, title, description, category, department_id,
                 raised_by_user_id, hod_user_id, priority, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                make_complaint_no(conn),
                "Login password reset request",
                "Sample complaint for checking CMS workflow.",
                "Access",
                admin_department_id,
                demo_user["id"] if demo_user else admin_user_id,
                demo_hod["id"] if demo_hod else admin_user_id,
                "Medium",
                "Submitted",
            ),
        )
        complaint_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO complaint_history
                (complaint_id, changed_by_user_id, old_status, new_status, remarks)
            VALUES (?, ?, ?, ?, ?)
            """,
            (complaint_id, admin_user_id, None, "Open", "Complaint created"),
        )


def make_complaint_no(conn: sqlite3.Connection) -> str:
    prefix = datetime.now().strftime("C%Y%m%d")
    row = conn.execute(
        "SELECT COUNT(*) AS total FROM complaint_master WHERE complaint_no LIKE ?",
        (f"{prefix}-%",),
    ).fetchone()
    return f"{prefix}-{row['total'] + 1:04d}"


def get_current_user_by_token(token: str | None) -> dict | None:
    if not token:
        return None
    user_db_id = SESSIONS.get(token)
    if not user_db_id:
        return None
    with get_db() as conn:
        return row_dict(
            conn.execute(
                """
                SELECT u.id, u.user_id, u.full_name, u.email, u.phone, u.is_active,
                       u.employee_id, e.department_id, d.dept_name,
                       r.role_code, r.role_name, r.can_manage_users,
                       r.can_manage_masters, r.can_manage_complaints
                FROM user_master u
                JOIN role_master r ON r.id = u.role_id
                LEFT JOIN employee_master e ON e.id = u.employee_id
                LEFT JOIN department_master d ON d.id = e.department_id
                WHERE u.id = ? AND u.is_active = 1
                """,
                (user_db_id,),
            ).fetchone()
        )


class CMSHandler(BaseHTTPRequestHandler):
    server_version = "KFL-CMS/1.0"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/login"):
            self.serve_template("login.html")
            return
        if path == "/admin":
            if not self.current_user():
                self.redirect("/")
                return
            self.serve_template("admin.html")
            return
        if path.startswith("/static/"):
            self.serve_static(path)
            return
        if path == "/api/session":
            self.handle_session()
            return
        if path == "/api/options":
            self.require_login(self.handle_options)
            return
        if path in API_GETTERS:
            self.require_login(lambda user: API_GETTERS[path](self, user))
            return
        self.send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/login":
            self.handle_login()
            return
        if path == "/api/logout":
            self.handle_logout()
            return
        if path == "/api/reset-password":
            self.require_login(lambda user: reset_password(self, user))
            return
        if path == "/api/bulk-import":
            self.require_login(lambda user: bulk_import(self, user))
            return
        if path in API_CREATORS:
            self.require_login(lambda user: API_CREATORS[path](self, user))
            return
        self.send_json(404, {"error": "Not found"})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if path in API_UPDATERS:
            self.require_login(lambda user: API_UPDATERS[path](self, user))
            return
        self.send_json(404, {"error": "Not found"})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path in API_DELETERS:
            self.require_login(lambda user: API_DELETERS[path](self, user))
            return
        self.send_json(404, {"error": "Not found"})

    def log_message(self, format: str, *args: object) -> None:
        timestamp = now_text()
        print(f"[{timestamp}] {self.address_string()} {format % args}")

    def parse_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b""
        content_type = self.headers.get("Content-Type", "")
        if "application/json" in content_type:
            return json.loads(raw.decode("utf-8") or "{}")
        data = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        return {key: values[-1] for key, values in data.items()}

    def send_json(self, status: int, payload: dict | list) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_template(self, filename: str) -> None:
        target = TEMPLATE_DIR / filename
        if not target.exists():
            self.send_json(404, {"error": "Template not found"})
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def serve_static(self, request_path: str) -> None:
        relative = request_path.removeprefix("/static/").replace("/", "\\")
        target = (STATIC_DIR / relative).resolve()
        if STATIC_DIR.resolve() not in target.parents or not target.is_file():
            self.send_json(404, {"error": "Static file not found"})
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, location: str) -> None:
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def current_user(self) -> dict | None:
        parsed = cookies.SimpleCookie(self.headers.get("Cookie"))
        morsel = parsed.get(SESSION_COOKIE)
        token = morsel.value if morsel else None
        return get_current_user_by_token(token)

    def require_login(self, callback) -> None:
        user = self.current_user()
        if not user:
            self.send_json(401, {"error": "Login required"})
            return
        callback(user)

    def require_master_access(self, user: dict) -> bool:
        if user["can_manage_masters"]:
            return True
        self.send_json(403, {"error": "Master access required"})
        return False

    def require_user_access(self, user: dict) -> bool:
        if user["can_manage_users"]:
            return True
        self.send_json(403, {"error": "User access required"})
        return False

    def handle_session(self) -> None:
        user = self.current_user()
        if not user:
            self.send_json(200, {"authenticated": False})
            return
        self.send_json(200, {"authenticated": True, "user": user})

    def handle_login(self) -> None:
        data = self.parse_body()
        user_id = clean_text(data.get("user_id"))
        password = str(data.get("password") or "")
        if not user_id or not password:
            self.send_json(400, {"error": "User ID and password are required"})
            return

        with get_db() as conn:
            row = conn.execute(
                """
                SELECT id, user_id, password_hash, is_active
                FROM user_master
                WHERE LOWER(user_id) = LOWER(?)
                """,
                (user_id,),
            ).fetchone()
            if not row or not row["is_active"] or row["password_hash"] != hash_password(password):
                self.send_json(401, {"error": "Invalid User ID or password"})
                return
            conn.execute(
                "UPDATE user_master SET last_login_at = CURRENT_TIMESTAMP WHERE id = ?",
                (row["id"],),
            )

        token = secrets.token_urlsafe(32)
        SESSIONS[token] = row["id"]
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header(
            "Set-Cookie",
            f"{SESSION_COOKIE}={token}; HttpOnly; Path=/; SameSite=Lax",
        )
        body = json.dumps({"ok": True, "redirect": "/admin"}).encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_logout(self) -> None:
        parsed = cookies.SimpleCookie(self.headers.get("Cookie"))
        morsel = parsed.get(SESSION_COOKIE)
        if morsel:
            SESSIONS.pop(morsel.value, None)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header(
            "Set-Cookie",
            f"{SESSION_COOKIE}=; HttpOnly; Path=/; Max-Age=0; SameSite=Lax",
        )
        body = json.dumps({"ok": True}).encode("utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_options(self, user: dict) -> None:
        with get_db() as conn:
            options = {
                "roles": rows_list(
                    conn.execute(
                        "SELECT id, role_code, role_name FROM role_master WHERE is_active = 1 ORDER BY priority, role_name"
                    ).fetchall()
                ),
                "departments": rows_list(
                    conn.execute(
                        "SELECT id, dept_code, dept_name FROM department_master WHERE is_active = 1 ORDER BY dept_name"
                    ).fetchall()
                ),
                "allDepartments": rows_list(
                    conn.execute(
                        "SELECT id, dept_code, dept_name, is_active FROM department_master ORDER BY dept_name"
                    ).fetchall()
                ),
                "designations": rows_list(
                    conn.execute(
                        "SELECT id, designation_code, designation_name FROM designation_master WHERE is_active = 1 ORDER BY designation_name"
                    ).fetchall()
                ),
                "employees": rows_list(
                    conn.execute(
                        "SELECT id, employee_code, employee_name FROM employee_master WHERE is_active = 1 ORDER BY employee_name"
                    ).fetchall()
                ),
                "users": rows_list(
                    conn.execute(
                        """
                        SELECT u.id, u.user_id, u.full_name, r.role_code, r.role_name,
                               e.department_id, d.dept_name
                        FROM user_master u
                        JOIN role_master r ON r.id = u.role_id
                        LEFT JOIN employee_master e ON e.id = u.employee_id
                        LEFT JOIN department_master d ON d.id = e.department_id
                        WHERE u.is_active = 1
                        ORDER BY u.full_name
                        """
                    ).fetchall()
                ),
            }
            options["hodUsers"] = [
                item for item in options["users"]
                if clean_text(item.get("role_code")).upper() in {"H", "HOD"}
            ]
            options["technicalUsers"] = [
                item for item in options["users"]
                if clean_text(item.get("role_code")).upper() in {"T", "TECH", "TECHNICAL"}
            ]
            options["supervisorUsers"] = [
                item for item in options["users"]
                if clean_text(item.get("role_code")).upper() in {"S", "SUP", "SUPERVISOR"}
            ]
            options["resetUsers"] = [
                item for item in options["users"]
                if clean_text(item.get("user_id")).lower() != "admin"
            ]
        self.send_json(200, options)


def clean_text(value: object, default: str = "") -> str:
    return str(value if value is not None else default).strip()


def optional_text(value: object) -> str | None:
    text = clean_text(value)
    return text or None


def int_value(value: object, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def optional_int(value: object) -> int | None:
    text = clean_text(value)
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def bool_value(value: object) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    return 1 if clean_text(value).lower() in {"1", "true", "yes", "on"} else 0


def role_code(user: dict) -> str:
    return clean_text(user.get("role_code")).upper()


def is_admin_user(user: dict) -> bool:
    return role_code(user) in {"A", "AD"} or bool(
        user.get("can_manage_users") or user.get("can_manage_masters")
    )


def is_hod_user(user: dict) -> bool:
    return role_code(user) in {"H", "HOD"}


def is_technical_user(user: dict) -> bool:
    return role_code(user) in {"T", "TECH", "TECHNICAL"}


def is_supervisor_user(user: dict) -> bool:
    return role_code(user) in {"S", "SUP", "SUPERVISOR"}


def audit_name(user: dict) -> str:
    return clean_text(user.get("user_id")) or clean_text(user.get("full_name")) or "system"


def valid_to_for_status(is_active: int) -> str:
    return INFINITE_VALID_TO if is_active else now_text()


def active_role_code_exists(
    conn: sqlite3.Connection,
    role_code: str,
    exclude_id: int | None = None,
) -> bool:
    query = "SELECT 1 FROM role_master WHERE UPPER(role_code) = UPPER(?) AND is_active = 1"
    params: list[object] = [role_code]
    if exclude_id:
        query += " AND id <> ?"
        params.append(exclude_id)
    return conn.execute(query, params).fetchone() is not None


def list_roles(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        refresh_master_usage(conn)
        rows = conn.execute(
            """
            SELECT id, role_code, role_name, priority, can_manage_users,
                   can_manage_masters, can_create_masters, can_update_masters,
                   can_view_masters, can_reset_own_password, can_manage_complaints,
                   is_active, used_flag, valid_from, valid_to, created_at,
                   created_by, updated_at, modified_by,
                   COALESCE(modified_at, updated_at) AS modified_at
            FROM role_master
            ORDER BY priority, role_name
            """
        ).fetchall()
    handler.send_json(200, rows_list(rows))


def create_role(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    payload = role_payload(data)
    if not payload["role_code"] or not payload["role_name"]:
        handler.send_json(400, {"error": "Role code and role name are required"})
        return
    with get_db() as conn:
        if payload["is_active"] and active_role_code_exists(conn, payload["role_code"]):
            handler.send_json(
                400,
                {
                    "error": "This role code is already active. Delete or deactivate the old role first."
                },
            )
            return
        try:
            conn.execute(
                """
                INSERT INTO role_master
                    (role_code, role_name, priority, can_manage_users,
                     can_manage_masters, can_create_masters, can_update_masters,
                     can_view_masters, can_reset_own_password,
                     can_manage_complaints, is_active, valid_from,
                     valid_to, created_by, modified_by, modified_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    payload["role_code"],
                    payload["role_name"],
                    payload["priority"],
                    payload["can_manage_users"],
                    payload["can_manage_masters"],
                    payload["can_create_masters"],
                    payload["can_update_masters"],
                    payload["can_view_masters"],
                    payload["can_reset_own_password"],
                    payload["can_manage_complaints"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    audit_name(user),
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(201, {"ok": True})


def update_role(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = role_payload(data)
    with get_db() as conn:
        if payload["is_active"] and active_role_code_exists(
            conn, payload["role_code"], exclude_id=record_id
        ):
            handler.send_json(
                400,
                {
                    "error": "This role code is already active. Delete or deactivate the old role first."
                },
            )
            return
        try:
            conn.execute(
                """
                UPDATE role_master
                SET role_code = ?, role_name = ?, priority = ?, can_manage_users = ?,
                    can_manage_masters = ?, can_create_masters = ?, can_update_masters = ?,
                    can_view_masters = ?, can_reset_own_password = ?,
                    can_manage_complaints = ?, is_active = ?,
                    valid_to = ?, updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                    modified_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    payload["role_code"],
                    payload["role_name"],
                    payload["priority"],
                    payload["can_manage_users"],
                    payload["can_manage_masters"],
                    payload["can_create_masters"],
                    payload["can_update_masters"],
                    payload["can_view_masters"],
                    payload["can_reset_own_password"],
                    payload["can_manage_complaints"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    record_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(200, {"ok": True})


def delete_role(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    with get_db() as conn:
        conn.execute(
            """
            UPDATE role_master
            SET is_active = 0, valid_to = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                modified_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (audit_name(user), record_id),
        )
    handler.send_json(200, {"ok": True})


def role_payload(data: dict) -> dict:
    return {
        "role_code": clean_text(data.get("role_code")).upper(),
        "role_name": clean_text(data.get("role_name")),
        "priority": int_value(data.get("priority"), 99),
        "can_manage_users": bool_value(data.get("can_manage_users")),
        "can_manage_masters": bool_value(data.get("can_manage_masters")),
        "can_create_masters": bool_value(data.get("can_create_masters")),
        "can_update_masters": bool_value(data.get("can_update_masters")),
        "can_view_masters": bool_value(data.get("can_view_masters")),
        "can_reset_own_password": bool_value(data.get("can_reset_own_password")),
        "can_manage_complaints": bool_value(data.get("can_manage_complaints")),
        "is_active": bool_value(data.get("is_active", 1)),
    }


def list_departments(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        refresh_master_usage(conn)
        rows = conn.execute(
            """
            SELECT id, dept_code, dept_name, description, is_active, used_flag,
                   valid_from, valid_to, created_at, created_by, updated_at,
                   modified_by, COALESCE(modified_at, updated_at) AS modified_at
            FROM department_master
            ORDER BY dept_name
            """
        ).fetchall()
    handler.send_json(200, rows_list(rows))


def create_department(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    payload = department_payload(data)
    if not payload["dept_code"] or not payload["dept_name"]:
        handler.send_json(400, {"error": "Department code and name are required"})
        return
    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO department_master
                    (dept_code, dept_name, description, is_active, valid_from, valid_to,
                     created_by, modified_by, modified_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    payload["dept_code"],
                    payload["dept_name"],
                    payload["description"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    audit_name(user),
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(201, {"ok": True})


def update_department(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = department_payload(data)
    with get_db() as conn:
        try:
            conn.execute(
                """
                UPDATE department_master
                SET dept_code = ?, dept_name = ?, description = COALESCE(?, description), is_active = ?,
                    valid_to = ?, updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                    modified_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    payload["dept_code"],
                    payload["dept_name"],
                    payload["description"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    record_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(200, {"ok": True})


def delete_department(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    with get_db() as conn:
        conn.execute(
            """
            UPDATE department_master
            SET is_active = 0, valid_to = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                modified_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (audit_name(user), record_id),
        )
    handler.send_json(200, {"ok": True})


def department_payload(data: dict) -> dict:
    return {
        "dept_code": clean_text(data.get("dept_code")).upper(),
        "dept_name": clean_text(data.get("dept_name")),
        "description": optional_text(data.get("description")),
        "is_active": bool_value(data.get("is_active", 1)),
    }


def list_designations(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        refresh_master_usage(conn)
        rows = conn.execute(
            """
            SELECT id, designation_code, designation_name, grade, is_active, used_flag,
                   valid_from, valid_to, created_at, created_by, updated_at,
                   modified_by, COALESCE(modified_at, updated_at) AS modified_at
            FROM designation_master
            ORDER BY designation_name
            """
        ).fetchall()
    handler.send_json(200, rows_list(rows))


def create_designation(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    payload = designation_payload(data)
    if not payload["designation_code"] or not payload["designation_name"]:
        handler.send_json(400, {"error": "Designation code and name are required"})
        return
    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO designation_master
                    (designation_code, designation_name, grade, is_active, valid_from,
                     valid_to, created_by, modified_by, modified_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (
                    payload["designation_code"],
                    payload["designation_name"],
                    payload["grade"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    audit_name(user),
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(201, {"ok": True})


def update_designation(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = designation_payload(data)
    with get_db() as conn:
        try:
            conn.execute(
                """
                UPDATE designation_master
                SET designation_code = ?, designation_name = ?, grade = COALESCE(?, grade), is_active = ?,
                    valid_to = ?, updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                    modified_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    payload["designation_code"],
                    payload["designation_name"],
                    payload["grade"],
                    payload["is_active"],
                    valid_to_for_status(payload["is_active"]),
                    audit_name(user),
                    record_id,
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(200, {"ok": True})


def delete_designation(handler: CMSHandler, user: dict) -> None:
    if not handler.require_master_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    with get_db() as conn:
        conn.execute(
            """
            UPDATE designation_master
            SET is_active = 0, valid_to = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP, modified_by = ?,
                modified_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (audit_name(user), record_id),
        )
    handler.send_json(200, {"ok": True})


def designation_payload(data: dict) -> dict:
    return {
        "designation_code": clean_text(data.get("designation_code")).upper(),
        "designation_name": clean_text(data.get("designation_name")),
        "grade": optional_text(data.get("grade")),
        "is_active": bool_value(data.get("is_active", 1)),
    }


def list_employees(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT e.id, e.employee_code, e.employee_name, e.gender,
                   e.department_id, d.dept_name, e.designation_id, des.designation_name,
                   e.email, e.phone, e.is_active, e.updated_at
            FROM employee_master e
            LEFT JOIN department_master d ON d.id = e.department_id
            LEFT JOIN designation_master des ON des.id = e.designation_id
            ORDER BY e.employee_name
            """
        ).fetchall()
    handler.send_json(200, rows_list(rows))


def create_employee(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    payload = employee_payload(data)
    if not payload["employee_code"] or not payload["employee_name"]:
        handler.send_json(400, {"error": "Employee code and name are required"})
        return
    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO employee_master
                    (employee_code, employee_name, gender, department_id, designation_id,
                     email, phone, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                tuple(payload.values()),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(201, {"ok": True})


def update_employee(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = employee_payload(data)
    with get_db() as conn:
        conn.execute(
            """
            UPDATE employee_master
            SET employee_code = ?, employee_name = ?, gender = ?, department_id = ?,
                designation_id = ?, email = ?, phone = ?, is_active = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (*payload.values(), record_id),
        )
        # Disabling an employee also disables every linked login.  This is
        # deliberately one-way: re-enabling the employee must not reactivate
        # a user account that was disabled independently.
        if not payload["is_active"]:
            conn.execute(
                """
                UPDATE user_master
                SET is_active = 0, updated_at = CURRENT_TIMESTAMP
                WHERE employee_id = ?
                """,
                (record_id,),
            )
    handler.send_json(200, {"ok": True})


def delete_employee(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    with get_db() as conn:
        conn.execute(
            """
            UPDATE employee_master
            SET is_active = 0, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (record_id,),
        )
        conn.execute(
            """
            UPDATE user_master
            SET is_active = 0, updated_at = CURRENT_TIMESTAMP
            WHERE employee_id = ?
            """,
            (record_id,),
        )
    handler.send_json(200, {"ok": True})


def employee_payload(data: dict) -> dict:
    return {
        "employee_code": clean_text(data.get("employee_code")).upper(),
        "employee_name": clean_text(data.get("employee_name")),
        "gender": optional_text(data.get("gender")),
        "department_id": optional_int(data.get("department_id")),
        "designation_id": optional_int(data.get("designation_id")),
        "email": optional_text(data.get("email")),
        "phone": optional_text(data.get("phone")),
        "is_active": bool_value(data.get("is_active", 1)),
    }


CSV_TEMPLATE_HEADERS = ("Depatment", "Designation", "Employee", "Role")


def reference_key(value: object) -> str:
    return clean_text(value).upper()


def employee_csv_parts(value: object) -> tuple[str, str]:
    """Return an employee code and display name from a CSV Employee cell."""
    employee = clean_text(value)
    if " - " in employee:
        code, name = (clean_text(part) for part in employee.split(" - ", 1))
        return code.upper(), name
    return employee.upper(), ""


def spreadsheet_column_index(reference: str) -> int:
    letters = "".join(character for character in reference if character.isalpha()).upper()
    index = 0
    for character in letters:
        index = (index * 26) + (ord(character) - ord("A") + 1)
    return index - 1


def spreadsheet_rows(file_name: str, file_data: str, csv_text: str) -> tuple[set[str], list[dict[str, object]]]:
    """Read the first worksheet of a CSV or .xlsx bulk-upload file."""
    if file_name.lower().endswith(".xlsx"):
        raw = base64.b64decode(file_data, validate=True)
        namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        with zipfile.ZipFile(io.BytesIO(raw)) as workbook:
            shared_strings: list[str] = []
            if "xl/sharedStrings.xml" in workbook.namelist():
                shared_root = ElementTree.fromstring(workbook.read("xl/sharedStrings.xml"))
                shared_strings = ["".join(item.itertext()) for item in shared_root.findall(f"{namespace}si")]
            sheet_names = sorted(name for name in workbook.namelist() if name.startswith("xl/worksheets/") and name.endswith(".xml"))
            if not sheet_names:
                raise ValueError("Excel file does not contain a worksheet")
            sheet_root = ElementTree.fromstring(workbook.read(sheet_names[0]))
            source_rows: list[list[str]] = []
            for row in sheet_root.findall(f".//{namespace}sheetData/{namespace}row"):
                values: list[str] = []
                for cell in row.findall(f"{namespace}c"):
                    column = spreadsheet_column_index(cell.get("r", ""))
                    while len(values) <= column:
                        values.append("")
                    value = cell.findtext(f"{namespace}v", "")
                    if cell.get("t") == "s" and value:
                        value = shared_strings[int(value)]
                    elif cell.get("t") == "inlineStr":
                        value = "".join(cell.find(f"{namespace}is").itertext()) if cell.find(f"{namespace}is") is not None else ""
                    values[column] = value
                if any(clean_text(value) for value in values):
                    source_rows.append(values)
        if not source_rows:
            return set(), []
        header_names = [clean_text(value) for value in source_rows[0]]
        headers = {reference_key(name) for name in header_names}
        return headers, [
            {header_names[index]: values[index] if index < len(values) else "" for index in range(len(header_names)) if header_names[index]}
            for values in source_rows[1:]
        ]

    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    headers = {reference_key(name) for name in (reader.fieldnames or [])}
    return headers, [
        {clean_text(key): value for key, value in row.items() if key is not None}
        for row in reader
    ]


def bulk_import(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return

    data = handler.parse_body()
    target = clean_text(data.get("target")).lower()
    file_name = clean_text(data.get("file_name"), "upload.csv")
    file_data = str(data.get("file_data") or "")
    csv_text = str(data.get("csv") or "")
    if target not in {"employees", "users"}:
        handler.send_json(400, {"error": "Choose Employee or User import"})
        return
    if not csv_text.strip() and not file_data:
        handler.send_json(400, {"error": "Choose a CSV or Excel file to import"})
        return

    try:
        headers, rows = spreadsheet_rows(file_name, file_data, csv_text)
    except (ValueError, csv.Error, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        handler.send_json(400, {"error": f"Invalid upload file: {exc}"})
        return

    if (
        not rows
        or not {"DESIGNATION", "EMPLOYEE", "ROLE"}.issubset(headers)
        or not {"DEPATMENT", "DEPARTMENT"}.intersection(headers)
    ):
        handler.send_json(400, {"error": "CSV headers must be: Depatment, Designation, Employee, Role"})
        return

    errors: list[str] = []
    prepared: list[tuple[str, str, sqlite3.Row | None, sqlite3.Row, sqlite3.Row, sqlite3.Row | None]] = []
    with get_db() as conn:
        departments = conn.execute("SELECT id, dept_code, dept_name FROM department_master WHERE is_active = 1").fetchall()
        designations = conn.execute("SELECT id, designation_code, designation_name FROM designation_master WHERE is_active = 1").fetchall()
        roles = conn.execute("SELECT id, role_code, role_name FROM role_master WHERE is_active = 1").fetchall()
        employees = conn.execute("SELECT id, employee_code, employee_name, is_active FROM employee_master").fetchall()
        users = conn.execute("SELECT id, user_id, employee_id FROM user_master").fetchall()

        def lookup(items: list[sqlite3.Row], value: object, *keys: str) -> sqlite3.Row | None:
            requested = reference_key(value)
            return next((item for item in items if requested in {reference_key(item[key]) for key in keys}), None)

        new_employee_codes: set[str] = set()
        for row_number, row in enumerate(rows, start=2):
            department_value = row.get("Depatment", row.get("Department", ""))
            department = lookup(departments, department_value, "dept_code", "dept_name")
            designation = lookup(designations, row.get("Designation", ""), "designation_code", "designation_name")
            employee_code, employee_name = employee_csv_parts(row.get("Employee", ""))
            employee = lookup(employees, employee_code, "employee_code") or lookup(employees, row.get("Employee", ""), "employee_name")
            if employee:
                employee_code = employee["employee_code"]
            role = lookup(roles, row.get("Role", ""), "role_code", "role_name") if target == "users" else None

            if not department:
                errors.append(f"Row {row_number}: department not found or inactive")
            if not designation:
                errors.append(f"Row {row_number}: designation not found or inactive")
            if not employee and not employee_name:
                errors.append(f"Row {row_number}: use Employee as CODE - Name when adding a new employee")
            if not employee and employee_code in new_employee_codes:
                errors.append(f"Row {row_number}: employee code {employee_code} is repeated")
            if target == "users" and not role:
                errors.append(f"Row {row_number}: role not found or inactive")
            if target == "users" and (
                not employee
                or not any(item["employee_id"] == employee["id"] for item in users)
            ):
                conflicting_user = next((item for item in users if reference_key(item["user_id"]) == employee_code), None)
                if conflicting_user:
                    errors.append(f"Row {row_number}: user ID {employee_code} is already assigned to another employee")
            if len(errors) >= 10:
                break
            if department and designation and (employee or employee_name) and (target != "users" or role):
                prepared.append((employee_code, employee_name, employee, department, designation, role))
                if not employee:
                    new_employee_codes.add(employee_code)

        if errors:
            handler.send_json(400, {"error": "Import was not applied. " + " | ".join(errors)})
            return

        added_employees = 0
        added_users = 0
        for employee_code, employee_name, employee, department, designation, role in prepared:
            if employee:
                conn.execute(
                    """
                    UPDATE employee_master
                    SET department_id = ?, designation_id = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                    """,
                    (department["id"], designation["id"], employee["id"]),
                )
                employee_id = employee["id"]
                employee_display_name = employee["employee_name"]
                employee_is_active = employee["is_active"]
            else:
                cursor = conn.execute(
                    """
                    INSERT INTO employee_master
                        (employee_code, employee_name, department_id, designation_id, is_active)
                    VALUES (?, ?, ?, ?, 1)
                    """,
                    (employee_code, employee_name, department["id"], designation["id"]),
                )
                employee_id = cursor.lastrowid
                employee_display_name = employee_name
                employee_is_active = 1
                added_employees += 1

            if target == "users" and role:
                existing_user = conn.execute(
                    "SELECT id FROM user_master WHERE employee_id = ?",
                    (employee_id,),
                ).fetchone()
                if existing_user:
                    conn.execute(
                        "UPDATE user_master SET role_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (role["id"], existing_user["id"]),
                    )
                else:
                    conn.execute(
                        """
                        INSERT INTO user_master
                            (user_id, password_hash, employee_id, role_id, full_name, is_active, must_reset_password)
                        VALUES (?, ?, ?, ?, ?, ?, 1)
                        """,
                        (employee_code, hash_password(DEFAULT_PASSWORD), employee_id, role["id"], employee_display_name, employee_is_active),
                    )
                    added_users += 1

    handler.send_json(200, {"ok": True, "employees_added": added_employees, "users_added": added_users, "rows_processed": len(prepared)})


def list_users(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.user_id, u.employee_id, e.employee_code, u.role_id, r.role_name,
                   u.full_name, u.email, u.phone, u.is_active, u.must_reset_password,
                   u.last_login_at, u.updated_at
            FROM user_master u
            LEFT JOIN employee_master e ON e.id = u.employee_id
            JOIN role_master r ON r.id = u.role_id
            ORDER BY u.full_name
            """
        ).fetchall()
    handler.send_json(200, rows_list(rows))


def create_user(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    payload = user_payload(data)
    password = clean_text(data.get("password")) or "Welcome@123"
    if not payload["user_id"] or not payload["full_name"] or not payload["role_id"]:
        handler.send_json(400, {"error": "User ID, full name, and role are required"})
        return
    with get_db() as conn:
        try:
            conn.execute(
                """
                INSERT INTO user_master
                    (user_id, password_hash, employee_id, role_id, full_name, email,
                     phone, is_active, must_reset_password)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["user_id"],
                    hash_password(password),
                    payload["employee_id"],
                    payload["role_id"],
                    payload["full_name"],
                    payload["email"],
                    payload["phone"],
                    payload["is_active"],
                    1,
                ),
            )
        except sqlite3.IntegrityError as exc:
            handler.send_json(400, {"error": str(exc)})
            return
    handler.send_json(201, {"ok": True})


def update_user(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = user_payload(data)
    with get_db() as conn:
        conn.execute(
            """
            UPDATE user_master
            SET user_id = ?, employee_id = ?, role_id = ?, full_name = ?, email = ?,
                phone = ?, is_active = ?, must_reset_password = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                payload["user_id"],
                payload["employee_id"],
                payload["role_id"],
                payload["full_name"],
                payload["email"],
                payload["phone"],
                payload["is_active"],
                bool_value(data.get("must_reset_password")),
                record_id,
            ),
        )
    handler.send_json(200, {"ok": True})


def delete_user(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    if record_id == int_value(user.get("id")):
        handler.send_json(400, {"error": "You cannot delete your own login user"})
        return
    with get_db() as conn:
        conn.execute(
            """
            UPDATE user_master
            SET is_active = 0, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (record_id,),
        )
    handler.send_json(200, {"ok": True})


def user_payload(data: dict) -> dict:
    return {
        "user_id": clean_text(data.get("user_id")),
        "employee_id": optional_int(data.get("employee_id")),
        "role_id": optional_int(data.get("role_id")),
        "full_name": clean_text(data.get("full_name")),
        "email": optional_text(data.get("email")),
        "phone": optional_text(data.get("phone")),
        "is_active": bool_value(data.get("is_active", 1)),
    }


def complaint_rows(
    conn: sqlite3.Connection,
    where_clause: str = "",
    params: tuple | list = (),
) -> list[sqlite3.Row]:
    where_sql = f"WHERE {where_clause}" if where_clause else ""
    return conn.execute(
        f"""
        SELECT c.id, c.complaint_no, c.title, c.description, c.category,
               c.department_id, d.dept_name, c.raised_by_user_id,
               raised.full_name AS raised_by_name, raised.user_id AS raised_by_login,
               c.hod_user_id, hod.full_name AS hod_name,
               c.assigned_to_user_id, assigned.full_name AS assigned_to_name,
               c.technical_user_id, tech.full_name AS technical_name,
               c.supervisor_user_id, sup.full_name AS supervisor_name,
               c.assigned_by_user_id, assigned_by.full_name AS assigned_by_name,
               c.assigned_at, c.target_date, c.priority, c.status,
               c.hod_remarks, c.technical_review, c.supervisor_review,
               c.resolution_notes, c.created_at, c.updated_at, c.closed_at
        FROM complaint_master c
        LEFT JOIN department_master d ON d.id = c.department_id
        JOIN user_master raised ON raised.id = c.raised_by_user_id
        LEFT JOIN user_master hod ON hod.id = c.hod_user_id
        LEFT JOIN user_master assigned ON assigned.id = c.assigned_to_user_id
        LEFT JOIN user_master tech ON tech.id = c.technical_user_id
        LEFT JOIN user_master sup ON sup.id = c.supervisor_user_id
        LEFT JOIN user_master assigned_by ON assigned_by.id = c.assigned_by_user_id
        {where_sql}
        ORDER BY c.created_at DESC
        """,
        params,
    ).fetchall()


def list_complaints(handler: CMSHandler, user: dict) -> None:
    if not is_admin_user(user):
        handler.send_json(403, {"error": "Administrator access required"})
        return
    with get_db() as conn:
        rows = complaint_rows(conn)
    handler.send_json(200, rows_list(rows))


def find_department_hod(conn: sqlite3.Connection, department_id: int | None) -> int | None:
    if not department_id:
        return None
    row = conn.execute(
        """
        SELECT u.id
        FROM user_master u
        JOIN role_master r ON r.id = u.role_id
        LEFT JOIN employee_master e ON e.id = u.employee_id
        WHERE u.is_active = 1
          AND r.is_active = 1
          AND UPPER(r.role_code) IN ('H', 'HOD')
          AND e.department_id = ?
        ORDER BY u.id
        LIMIT 1
        """,
        (department_id,),
    ).fetchone()
    return row["id"] if row else None


def list_my_complaints(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        rows = complaint_rows(conn, "c.raised_by_user_id = ?", (user["id"],))
    handler.send_json(200, rows_list(rows))


def create_my_complaint(handler: CMSHandler, user: dict) -> None:
    data = handler.parse_body()
    payload = complaint_payload(data, user)
    if not payload["title"] or not payload["description"] or not payload["department_id"]:
        handler.send_json(400, {"error": "Title, department, and details are required"})
        return
    with get_db() as conn:
        complaint_no = make_complaint_no(conn)
        hod_user_id = find_department_hod(conn, payload["department_id"])
        conn.execute(
            """
            INSERT INTO complaint_master
                (complaint_no, title, description, category, department_id,
                 raised_by_user_id, hod_user_id, priority, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                complaint_no,
                payload["title"],
                payload["description"],
                payload["category"],
                payload["department_id"],
                user["id"],
                hod_user_id,
                payload["priority"],
                "Submitted",
            ),
        )
        complaint_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO complaint_history
                (complaint_id, changed_by_user_id, old_status, new_status, remarks)
            VALUES (?, ?, ?, ?, ?)
            """,
            (complaint_id, user["id"], None, "Submitted", "Complaint submitted"),
        )
    handler.send_json(201, {"ok": True, "complaint_no": complaint_no})


def list_hod_complaints(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        if is_admin_user(user):
            rows = complaint_rows(conn)
        elif is_hod_user(user):
            rows = complaint_rows(
                conn,
                "c.department_id = ? OR c.hod_user_id = ?",
                (user.get("department_id"), user["id"]),
            )
        else:
            handler.send_json(403, {"error": "HOD access required"})
            return
    handler.send_json(200, rows_list(rows))


def update_hod_complaint(handler: CMSHandler, user: dict) -> None:
    if not (is_admin_user(user) or is_hod_user(user)):
        handler.send_json(403, {"error": "HOD access required"})
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    technical_user_id = optional_int(data.get("technical_user_id"))
    supervisor_user_id = optional_int(data.get("supervisor_user_id"))
    target_date = optional_text(data.get("target_date"))
    hod_remarks = optional_text(data.get("hod_remarks"))
    status = clean_text(data.get("status"), "Assigned") or "Assigned"
    if not technical_user_id or not supervisor_user_id:
        handler.send_json(400, {"error": "Technical person and supervisor are required"})
        return
    with get_db() as conn:
        old = conn.execute(
            "SELECT status, department_id FROM complaint_master WHERE id = ?",
            (record_id,),
        ).fetchone()
        if not old:
            handler.send_json(404, {"error": "Complaint not found"})
            return
        if is_hod_user(user) and old["department_id"] != user.get("department_id"):
            handler.send_json(403, {"error": "This complaint belongs to another department"})
            return
        conn.execute(
            """
            UPDATE complaint_master
            SET hod_user_id = COALESCE(hod_user_id, ?),
                technical_user_id = ?, assigned_to_user_id = ?,
                supervisor_user_id = ?, assigned_by_user_id = ?,
                assigned_at = COALESCE(assigned_at, CURRENT_TIMESTAMP),
                target_date = ?, hod_remarks = ?, status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                user["id"],
                technical_user_id,
                technical_user_id,
                supervisor_user_id,
                user["id"],
                target_date,
                hod_remarks,
                status,
                record_id,
            ),
        )
        if old["status"] != status:
            conn.execute(
                """
                INSERT INTO complaint_history
                    (complaint_id, changed_by_user_id, old_status, new_status, remarks)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record_id, user["id"], old["status"], status, hod_remarks or "Assigned by HOD"),
            )
    handler.send_json(200, {"ok": True})


def list_technical_complaints(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        if is_admin_user(user):
            rows = complaint_rows(conn, "c.technical_user_id IS NOT NULL")
        elif is_technical_user(user):
            rows = complaint_rows(conn, "c.technical_user_id = ?", (user["id"],))
        else:
            handler.send_json(403, {"error": "Technical access required"})
            return
    handler.send_json(200, rows_list(rows))


def update_technical_complaint(handler: CMSHandler, user: dict) -> None:
    if not (is_admin_user(user) or is_technical_user(user)):
        handler.send_json(403, {"error": "Technical access required"})
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    technical_review = optional_text(data.get("technical_review"))
    resolution_notes = optional_text(data.get("resolution_notes"))
    status = clean_text(data.get("status"), "Technical Review Submitted") or "Technical Review Submitted"
    with get_db() as conn:
        old = conn.execute(
            "SELECT status, technical_user_id FROM complaint_master WHERE id = ?",
            (record_id,),
        ).fetchone()
        if not old:
            handler.send_json(404, {"error": "Complaint not found"})
            return
        if is_technical_user(user) and old["technical_user_id"] != user["id"]:
            handler.send_json(403, {"error": "This complaint is assigned to another technical user"})
            return
        conn.execute(
            """
            UPDATE complaint_master
            SET technical_review = ?, resolution_notes = ?, status = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (technical_review, resolution_notes, status, record_id),
        )
        if old["status"] != status:
            conn.execute(
                """
                INSERT INTO complaint_history
                    (complaint_id, changed_by_user_id, old_status, new_status, remarks)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record_id, user["id"], old["status"], status, technical_review or "Technical review submitted"),
            )
    handler.send_json(200, {"ok": True})


def list_supervisor_complaints(handler: CMSHandler, user: dict) -> None:
    with get_db() as conn:
        if is_admin_user(user):
            rows = complaint_rows(conn, "c.supervisor_user_id IS NOT NULL")
        elif is_supervisor_user(user):
            rows = complaint_rows(conn, "c.supervisor_user_id = ?", (user["id"],))
        else:
            handler.send_json(403, {"error": "Supervisor access required"})
            return
    handler.send_json(200, rows_list(rows))


def update_supervisor_complaint(handler: CMSHandler, user: dict) -> None:
    if not (is_admin_user(user) or is_supervisor_user(user)):
        handler.send_json(403, {"error": "Supervisor access required"})
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    supervisor_review = optional_text(data.get("supervisor_review"))
    status = clean_text(data.get("status"), "Supervisor Review Submitted") or "Supervisor Review Submitted"
    closed_at = now_text() if status == "Closed" else None
    with get_db() as conn:
        old = conn.execute(
            "SELECT status, supervisor_user_id FROM complaint_master WHERE id = ?",
            (record_id,),
        ).fetchone()
        if not old:
            handler.send_json(404, {"error": "Complaint not found"})
            return
        if is_supervisor_user(user) and old["supervisor_user_id"] != user["id"]:
            handler.send_json(403, {"error": "This complaint is assigned to another supervisor"})
            return
        conn.execute(
            """
            UPDATE complaint_master
            SET supervisor_review = ?, status = ?, closed_at = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (supervisor_review, status, closed_at, record_id),
        )
        if old["status"] != status:
            conn.execute(
                """
                INSERT INTO complaint_history
                    (complaint_id, changed_by_user_id, old_status, new_status, remarks)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record_id, user["id"], old["status"], status, supervisor_review or "Supervisor review submitted"),
            )
    handler.send_json(200, {"ok": True})


def create_complaint(handler: CMSHandler, user: dict) -> None:
    if not is_admin_user(user):
        handler.send_json(403, {"error": "Administrator access required"})
        return
    data = handler.parse_body()
    payload = complaint_payload(data, user)
    if not payload["title"] or not payload["description"]:
        handler.send_json(400, {"error": "Complaint title and description are required"})
        return
    with get_db() as conn:
        complaint_no = clean_text(data.get("complaint_no")) or make_complaint_no(conn)
        conn.execute(
            """
            INSERT INTO complaint_master
                (complaint_no, title, description, category, department_id,
                 raised_by_user_id, hod_user_id, assigned_to_user_id,
                 technical_user_id, supervisor_user_id, assigned_by_user_id,
                 assigned_at, target_date, priority, status, hod_remarks,
                 technical_review, supervisor_review, resolution_notes, closed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                complaint_no,
                payload["title"],
                payload["description"],
                payload["category"],
                payload["department_id"],
                payload["raised_by_user_id"],
                payload["hod_user_id"],
                payload["assigned_to_user_id"],
                payload["technical_user_id"],
                payload["supervisor_user_id"],
                user["id"],
                now_text() if payload["technical_user_id"] or payload["supervisor_user_id"] else None,
                payload["target_date"],
                payload["priority"],
                payload["status"],
                payload["hod_remarks"],
                payload["technical_review"],
                payload["supervisor_review"],
                payload["resolution_notes"],
                now_text() if payload["status"] == "Closed" else None,
            ),
        )
        complaint_id = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO complaint_history
                (complaint_id, changed_by_user_id, old_status, new_status, remarks)
            VALUES (?, ?, ?, ?, ?)
            """,
            (complaint_id, user["id"], None, payload["status"], "Complaint created"),
        )
    handler.send_json(201, {"ok": True})


def update_complaint(handler: CMSHandler, user: dict) -> None:
    if not is_admin_user(user):
        handler.send_json(403, {"error": "Administrator access required"})
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    payload = complaint_payload(data, user)
    with get_db() as conn:
        old = conn.execute(
            "SELECT status FROM complaint_master WHERE id = ?",
            (record_id,),
        ).fetchone()
        if not old:
            handler.send_json(404, {"error": "Complaint not found"})
            return
        closed_at = now_text() if payload["status"] == "Closed" else None
        conn.execute(
            """
            UPDATE complaint_master
            SET title = ?, description = ?, category = ?, department_id = ?,
                raised_by_user_id = ?, hod_user_id = ?, assigned_to_user_id = ?,
                technical_user_id = ?, supervisor_user_id = ?, target_date = ?,
                priority = ?, status = ?, hod_remarks = ?, technical_review = ?,
                supervisor_review = ?, resolution_notes = ?, closed_at = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                payload["title"],
                payload["description"],
                payload["category"],
                payload["department_id"],
                payload["raised_by_user_id"],
                payload["hod_user_id"],
                payload["assigned_to_user_id"],
                payload["technical_user_id"],
                payload["supervisor_user_id"],
                payload["target_date"],
                payload["priority"],
                payload["status"],
                payload["hod_remarks"],
                payload["technical_review"],
                payload["supervisor_review"],
                payload["resolution_notes"],
                closed_at,
                record_id,
            ),
        )
        if old["status"] != payload["status"]:
            conn.execute(
                """
                INSERT INTO complaint_history
                    (complaint_id, changed_by_user_id, old_status, new_status, remarks)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record_id,
                    user["id"],
                    old["status"],
                    payload["status"],
                    payload["resolution_notes"] or "Status updated",
                ),
            )
    handler.send_json(200, {"ok": True})


def delete_complaint(handler: CMSHandler, user: dict) -> None:
    if not is_admin_user(user):
        handler.send_json(403, {"error": "Administrator access required"})
        return
    data = handler.parse_body()
    record_id = int_value(data.get("id"))
    with get_db() as conn:
        conn.execute("DELETE FROM complaint_master WHERE id = ?", (record_id,))
    handler.send_json(200, {"ok": True})


def complaint_payload(data: dict, user: dict) -> dict:
    return {
        "title": clean_text(data.get("title")),
        "description": clean_text(data.get("description")),
        "category": clean_text(data.get("category"), "General") or "General",
        "department_id": optional_int(data.get("department_id")),
        "raised_by_user_id": optional_int(data.get("raised_by_user_id")) or user["id"],
        "hod_user_id": optional_int(data.get("hod_user_id")),
        "assigned_to_user_id": optional_int(data.get("assigned_to_user_id")),
        "technical_user_id": optional_int(data.get("technical_user_id"))
        or optional_int(data.get("assigned_to_user_id")),
        "supervisor_user_id": optional_int(data.get("supervisor_user_id")),
        "target_date": optional_text(data.get("target_date")),
        "priority": clean_text(data.get("priority"), "Medium") or "Medium",
        "status": clean_text(data.get("status"), "Submitted") or "Submitted",
        "hod_remarks": optional_text(data.get("hod_remarks")),
        "technical_review": optional_text(data.get("technical_review")),
        "supervisor_review": optional_text(data.get("supervisor_review")),
        "resolution_notes": optional_text(data.get("resolution_notes")),
    }


def reset_password(handler: CMSHandler, user: dict) -> None:
    if not handler.require_user_access(user):
        return
    data = handler.parse_body()
    if clean_text(data.get("action")) == "admin":
        old_password = str(data.get("old_password") or "")
        new_password = str(data.get("new_password") or "")
        if clean_text(user.get("user_id")).lower() != "admin":
            handler.send_json(403, {"error": "Only the administrator can change the administrator password"})
            return
        if not old_password or not new_password:
            handler.send_json(400, {"error": "Current and new passwords are required"})
            return
        if len(new_password) < 6:
            handler.send_json(400, {"error": "Password must be at least 6 characters"})
            return
        with get_db() as conn:
            account = conn.execute(
                "SELECT password_hash FROM user_master WHERE id = ? AND LOWER(user_id) = 'admin'",
                (user["id"],),
            ).fetchone()
            if not account or account["password_hash"] != hash_password(old_password):
                handler.send_json(400, {"error": "Current password is incorrect"})
                return
            conn.execute(
                """
                UPDATE user_master
                SET password_hash = ?, must_reset_password = 0, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (hash_password(new_password), user["id"]),
            )
        handler.send_json(200, {"ok": True})
        return

    target_user_id = optional_int(data.get("target_user_id"))
    department_id = optional_int(data.get("department_id"))
    if not target_user_id or not department_id:
        handler.send_json(400, {"error": "Department and user are required"})
        return
    with get_db() as conn:
        target = conn.execute(
            """
            SELECT u.id
            FROM user_master u
            JOIN employee_master e ON e.id = u.employee_id
            WHERE u.id = ? AND e.department_id = ?
              AND LOWER(u.user_id) <> 'admin'
              AND UPPER(e.employee_code) <> 'KFL001'
            """,
            (target_user_id, department_id),
        ).fetchone()
        if not target:
            handler.send_json(400, {"error": "Choose a user from the selected department"})
            return
        conn.execute(
            """
            UPDATE user_master
            SET password_hash = ?, must_reset_password = 1, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (hash_password(DEFAULT_PASSWORD), target_user_id),
        )
    handler.send_json(200, {"ok": True})


API_GETTERS = {
    "/api/roles": list_roles,
    "/api/departments": list_departments,
    "/api/designations": list_designations,
    "/api/employees": list_employees,
    "/api/users": list_users,
    "/api/complaints": list_complaints,
    "/api/my-complaints": list_my_complaints,
    "/api/hod-complaints": list_hod_complaints,
    "/api/technical-complaints": list_technical_complaints,
    "/api/supervisor-complaints": list_supervisor_complaints,
}

API_CREATORS = {
    "/api/roles": create_role,
    "/api/departments": create_department,
    "/api/designations": create_designation,
    "/api/employees": create_employee,
    "/api/users": create_user,
    "/api/complaints": create_complaint,
    "/api/my-complaints": create_my_complaint,
}

API_UPDATERS = {
    "/api/roles": update_role,
    "/api/departments": update_department,
    "/api/designations": update_designation,
    "/api/employees": update_employee,
    "/api/users": update_user,
    "/api/complaints": update_complaint,
    "/api/hod-complaints": update_hod_complaint,
    "/api/technical-complaints": update_technical_complaint,
    "/api/supervisor-complaints": update_supervisor_complaint,
}

API_DELETERS = {
    "/api/roles": delete_role,
    "/api/departments": delete_department,
    "/api/designations": delete_designation,
    "/api/employees": delete_employee,
    "/api/users": delete_user,
    "/api/complaints": delete_complaint,
}


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    init_db()
    server = ThreadingHTTPServer((host, port), CMSHandler)
    print(f"KFL CMS running at http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    run()
