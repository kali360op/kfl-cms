PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS role_master (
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
    valid_from TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    valid_to TEXT NOT NULL DEFAULT '9999-12-31',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT NOT NULL DEFAULT 'system',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    modified_by TEXT,
    modified_at TEXT
);

CREATE TABLE IF NOT EXISTS department_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dept_code TEXT NOT NULL UNIQUE,
    dept_name TEXT NOT NULL,
    description TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    used_flag INTEGER NOT NULL DEFAULT 0,
    valid_from TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    valid_to TEXT NOT NULL DEFAULT '9999-12-31',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT NOT NULL DEFAULT 'system',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    modified_by TEXT,
    modified_at TEXT
);

CREATE TABLE IF NOT EXISTS designation_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    designation_code TEXT NOT NULL UNIQUE,
    designation_name TEXT NOT NULL,
    grade TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    used_flag INTEGER NOT NULL DEFAULT 0,
    valid_from TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    valid_to TEXT NOT NULL DEFAULT '9999-12-31',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT NOT NULL DEFAULT 'system',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    modified_by TEXT,
    modified_at TEXT
);

CREATE TABLE IF NOT EXISTS employee_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_code TEXT NOT NULL UNIQUE,
    employee_name TEXT NOT NULL,
    gender TEXT,
    department_id INTEGER,
    designation_id INTEGER,
    email TEXT,
    phone TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (department_id) REFERENCES department_master(id),
    FOREIGN KEY (designation_id) REFERENCES designation_master(id)
);

CREATE TABLE IF NOT EXISTS user_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    employee_id INTEGER,
    role_id INTEGER NOT NULL,
    full_name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    must_reset_password INTEGER NOT NULL DEFAULT 0,
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_id) REFERENCES employee_master(id),
    FOREIGN KEY (role_id) REFERENCES role_master(id)
);

CREATE TABLE IF NOT EXISTS complaint_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_no TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'General',
    department_id INTEGER,
    raised_by_user_id INTEGER NOT NULL,
    hod_user_id INTEGER,
    assigned_to_user_id INTEGER,
    technical_user_id INTEGER,
    supervisor_user_id INTEGER,
    assigned_by_user_id INTEGER,
    assigned_at TEXT,
    target_date TEXT,
    priority TEXT NOT NULL DEFAULT 'Medium',
    status TEXT NOT NULL DEFAULT 'Submitted',
    hod_remarks TEXT,
    technical_review TEXT,
    supervisor_review TEXT,
    resolution_notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at TEXT,
    FOREIGN KEY (department_id) REFERENCES department_master(id),
    FOREIGN KEY (raised_by_user_id) REFERENCES user_master(id),
    FOREIGN KEY (hod_user_id) REFERENCES user_master(id),
    FOREIGN KEY (assigned_to_user_id) REFERENCES user_master(id),
    FOREIGN KEY (technical_user_id) REFERENCES user_master(id),
    FOREIGN KEY (supervisor_user_id) REFERENCES user_master(id),
    FOREIGN KEY (assigned_by_user_id) REFERENCES user_master(id)
);

CREATE TABLE IF NOT EXISTS complaint_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    changed_by_user_id INTEGER NOT NULL,
    old_status TEXT,
    new_status TEXT NOT NULL,
    remarks TEXT,
    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (complaint_id) REFERENCES complaint_master(id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by_user_id) REFERENCES user_master(id)
);

CREATE INDEX IF NOT EXISTS idx_user_role ON user_master(role_id);
CREATE INDEX IF NOT EXISTS idx_employee_department ON employee_master(department_id);
CREATE INDEX IF NOT EXISTS idx_complaint_status ON complaint_master(status);
CREATE INDEX IF NOT EXISTS idx_complaint_department ON complaint_master(department_id);
CREATE INDEX IF NOT EXISTS idx_role_active_code ON role_master(role_code, is_active);
