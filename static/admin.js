const state = {
    user: null,
    options: {},
    activeModule: "users",
    data: [],
    editing: null,
    filter: "",
    notice: "",
};

const priorities = ["Low", "Medium", "High", "Critical"];
const statuses = [
    "Submitted",
    "Assigned",
    "In Progress",
    "Technical Review Submitted",
    "Supervisor Review Submitted",
    "Resolved",
    "Closed",
    "Reopened",
];
const hodStatuses = ["Assigned", "In Progress", "Rejected"];
const technicalStatuses = ["In Progress", "Technical Review Submitted", "Resolved"];
const supervisorStatuses = ["Supervisor Review Submitted", "Closed", "Reopened"];
const categories = ["General", "Access", "IT", "Maintenance", "HR", "Operations"];
const infiniteValidity = "9999-12-31";
const masterAuditColumns = [
    { key: "used_flag", label: "Used", render: (row) => usedBadge(row.used_flag) },
    { key: "valid_to", label: "Valid To", render: (row) => validityText(row.valid_to) },
    { key: "created_at", label: "Created" },
    { key: "created_by", label: "Created By" },
    { key: "modified_by", label: "Modified By", render: (row) => row.modified_by || "-" },
    { key: "modified_at", label: "Mod. Date", render: (row) => row.modified_at || "-" },
];

const moduleDefs = {
    users: {
        title: "User Master",
        kicker: "Administrator",
        endpoint: "/api/users",
        listLabel: "Users",
        deleteLabel: "Disable",
        bulkImport: true,
        fields: [
            { name: "user_id", label: "User ID", required: true },
            { name: "full_name", label: "Full Name", required: true },
            { name: "employee_id", label: "Employee", type: "select", options: "employees", labelFrom: employeeLabel },
            { name: "role_id", label: "Role", type: "select", options: "roles", labelFrom: roleLabel, required: true },
            { name: "email", label: "Email", type: "email" },
            { name: "phone", label: "Phone" },
            { name: "password", label: "Password", type: "password", hideWhenEditing: true },
            { name: "must_reset_password", label: "Must reset password", type: "checkbox" },
            { name: "is_active", label: "Active", type: "checkbox", defaultValue: 1 },
        ],
        columns: [
            { key: "user_id", label: "User ID" },
            { key: "full_name", label: "Name" },
            { key: "role_name", label: "Role" },
            { key: "employee_code", label: "Emp. Code" },
            { key: "email", label: "Email" },
            { key: "is_active", label: "Status", render: (row) => activeBadge(row.is_active) },
            { key: "last_login_at", label: "Last Login", render: (row) => row.last_login_at || "-" },
        ],
    },
    employees: {
        title: "Employee Master",
        kicker: "Administrator",
        endpoint: "/api/employees",
        listLabel: "Employees",
        deleteLabel: "Disable",
        bulkImport: true,
        fields: [
            { name: "employee_code", label: "Employee Code", required: true },
            { name: "employee_name", label: "Employee Name", required: true },
            { name: "gender", label: "Gender", type: "select", choices: ["Not Specified", "Female", "Male", "Other"] },
            { name: "department_id", label: "Department", type: "select", options: "departments", labelFrom: departmentLabel },
            { name: "designation_id", label: "Designation", type: "select", options: "designations", labelFrom: designationLabel },
            { name: "email", label: "Email", type: "email" },
            { name: "phone", label: "Phone" },
            { name: "is_active", label: "Active", type: "checkbox", defaultValue: 1 },
        ],
        columns: [
            { key: "employee_code", label: "Emp. Code" },
            { key: "employee_name", label: "Name" },
            { key: "gender", label: "Gender" },
            { key: "dept_name", label: "Department" },
            { key: "designation_name", label: "Designation" },
            { key: "email", label: "Email" },
            { key: "phone", label: "Phone" },
            { key: "is_active", label: "Status", render: (row) => activeBadge(row.is_active) },
        ],
    },
    departments: {
        title: "Department Master",
        kicker: "Administrator",
        endpoint: "/api/departments",
        listLabel: "Departments",
        showAddButton: false,
        fields: [
            { name: "dept_code", label: "Dept. Code", required: true },
            { name: "dept_name", label: "Dept. Name", required: true },
            { name: "is_active", label: "Active", type: "checkbox", defaultValue: 1 },
        ],
        columns: [
            { key: "dept_code", label: "Dept. Code" },
            { key: "dept_name", label: "Department" },
            { key: "description", label: "Description" },
            { key: "is_active", label: "Status", render: (row) => activeBadge(row.is_active) },
            ...masterAuditColumns,
        ],
    },
    designations: {
        title: "Designation Master",
        kicker: "Administrator",
        endpoint: "/api/designations",
        listLabel: "Designations",
        showAddButton: false,
        fields: [
            { name: "designation_code", label: "Designation Code", required: true },
            { name: "designation_name", label: "Designation Name", required: true },
            { name: "is_active", label: "Active", type: "checkbox", defaultValue: 1 },
        ],
        columns: [
            { key: "designation_code", label: "Desig. Code" },
            { key: "designation_name", label: "Designation" },
            { key: "grade", label: "Grade" },
            { key: "is_active", label: "Status", render: (row) => activeBadge(row.is_active) },
            ...masterAuditColumns,
        ],
    },
    roles: {
        title: "Role Master",
        kicker: "Administrator",
        endpoint: "/api/roles",
        listLabel: "Roles",
        showAddButton: false,
        fields: [
            { name: "role_code", label: "Role Code", required: true },
            { name: "role_name", label: "Role Name", required: true },
            { name: "priority", label: "Priority", type: "number", defaultValue: 99 },
            { name: "can_manage_users", label: "Users access", type: "checkbox" },
            { name: "can_manage_masters", label: "Master access", type: "checkbox" },
            { name: "can_create_masters", label: "Create Master Data", type: "checkbox" },
            { name: "can_update_masters", label: "Update Master Data", type: "checkbox" },
            { name: "can_view_masters", label: "View Master Data", type: "checkbox" },
            { name: "can_reset_own_password", label: "Self Password Reset", type: "checkbox" },
            { name: "can_manage_complaints", label: "CMS access", type: "checkbox", defaultValue: 1 },
            { name: "is_active", label: "Active", type: "checkbox", defaultValue: 1 },
        ],
        columns: [
            { key: "role_code", label: "Role Code" },
            { key: "role_name", label: "Role Name" },
            { key: "priority", label: "Priority" },
            { key: "permissions", label: "Access", render: permissionBadges },
            { key: "is_active", label: "Status", render: (row) => activeBadge(row.is_active) },
            ...masterAuditColumns,
        ],
    },
    complaints: {
        title: "CMS",
        kicker: "Complaint System",
        endpoint: "/api/complaints",
        listLabel: "Complaints",
        showAddButton: false,
        fields: [
            { name: "title", label: "Complaint Title", required: true, className: "wide" },
            { name: "category", label: "Category", type: "select", choices: categories, defaultValue: "General" },
            { name: "department_id", label: "Department", type: "select", options: "departments", labelFrom: departmentLabel },
            { name: "raised_by_user_id", label: "Raised By", type: "select", options: "users", labelFrom: userLabel, defaultFromUser: true },
            { name: "hod_user_id", label: "HOD", type: "select", options: "hodUsers", labelFrom: userLabel },
            { name: "technical_user_id", label: "Technical Person", type: "select", options: "technicalUsers", labelFrom: userLabel },
            { name: "supervisor_user_id", label: "Supervisor", type: "select", options: "supervisorUsers", labelFrom: userLabel },
            { name: "target_date", label: "Target Date", type: "date" },
            { name: "priority", label: "Priority", type: "select", choices: priorities, defaultValue: "Medium" },
            { name: "status", label: "Status", type: "select", choices: statuses, defaultValue: "Submitted" },
            { name: "description", label: "Description", type: "textarea", className: "full", required: true },
            { name: "hod_remarks", label: "HOD Remarks", type: "textarea", className: "full" },
            { name: "technical_review", label: "Technical Review", type: "textarea", className: "full" },
            { name: "supervisor_review", label: "Supervisor Review", type: "textarea", className: "full" },
            { name: "resolution_notes", label: "Resolution Notes", type: "textarea", className: "full" },
        ],
        columns: [
            { key: "complaint_no", label: "Complaint No." },
            { key: "title", label: "Title" },
            { key: "category", label: "Category" },
            { key: "dept_name", label: "Department" },
            { key: "raised_by_name", label: "Raised By" },
            { key: "hod_name", label: "HOD" },
            { key: "technical_name", label: "Technical" },
            { key: "supervisor_name", label: "Supervisor" },
            { key: "priority", label: "Priority", render: priorityBadge },
            { key: "status", label: "Status", render: statusBadge },
            { key: "assigned_at", label: "DOA", render: (row) => row.assigned_at || "-" },
            { key: "target_date", label: "Target" },
            { key: "created_at", label: "Created" },
        ],
    },
    myComplaints: {
        title: "My Complaints",
        kicker: "Complaint Registration",
        endpoint: "/api/my-complaints",
        listLabel: "Submitted Complaints",
        allowEdit: false,
        allowDelete: false,
        fields: [
            { name: "title", label: "Complaint Title", required: true, className: "wide" },
            { name: "department_id", label: "To Department", type: "select", options: "departments", labelFrom: departmentLabel, required: true },
            { name: "category", label: "Category", type: "select", choices: categories, defaultValue: "General" },
            { name: "priority", label: "Priority", type: "select", choices: priorities, defaultValue: "Medium" },
            { name: "description", label: "Issue Details", type: "textarea", className: "full", required: true },
        ],
        columns: [
            { key: "created_at", label: "Date" },
            { key: "complaint_no", label: "Complaint No." },
            { key: "title", label: "Complaint Details" },
            { key: "dept_name", label: "To Dept." },
            { key: "hod_name", label: "HOD" },
            { key: "technical_name", label: "Technical" },
            { key: "supervisor_name", label: "Supervisor" },
            { key: "status", label: "Status", render: statusBadge },
            { key: "technical_review", label: "Technical Review", render: (row) => row.technical_review || "-" },
            { key: "supervisor_review", label: "Supervisor Review", render: (row) => row.supervisor_review || "-" },
        ],
    },
    hodDashboard: {
        title: "HOD Dashboard",
        kicker: "Assign Complaint",
        endpoint: "/api/hod-complaints",
        listLabel: "Department Complaints",
        allowAdd: false,
        allowDelete: false,
        fields: [
            { name: "technical_user_id", label: "Assigned To", type: "select", options: "technicalUsers", labelFrom: userLabel, required: true },
            { name: "supervisor_user_id", label: "Supervisor", type: "select", options: "supervisorUsers", labelFrom: userLabel, required: true },
            { name: "target_date", label: "Target Date", type: "date" },
            { name: "status", label: "Status", type: "select", choices: hodStatuses, defaultValue: "Assigned" },
            { name: "hod_remarks", label: "Remarks", type: "textarea", className: "full" },
        ],
        columns: [
            { key: "created_at", label: "Date" },
            { key: "complaint_no", label: "Complaint No." },
            { key: "title", label: "Complaint Details" },
            { key: "raised_by_name", label: "From" },
            { key: "dept_name", label: "Dept." },
            { key: "technical_name", label: "Assigned To" },
            { key: "supervisor_name", label: "Supervisor" },
            { key: "assigned_at", label: "DOA", render: (row) => row.assigned_at || "-" },
            { key: "target_date", label: "DOC" },
            { key: "status", label: "Status", render: statusBadge },
        ],
    },
    technicalDashboard: {
        title: "Technical Dashboard",
        kicker: "Assigned To",
        endpoint: "/api/technical-complaints",
        listLabel: "Assigned Complaints",
        allowAdd: false,
        allowDelete: false,
        fields: [
            { name: "status", label: "Status", type: "select", choices: technicalStatuses, defaultValue: "Technical Review Submitted" },
            { name: "technical_review", label: "Technical Review", type: "textarea", className: "full", required: true },
            { name: "resolution_notes", label: "Report / Remarks", type: "textarea", className: "full" },
        ],
        columns: [
            { key: "assigned_at", label: "Date" },
            { key: "complaint_no", label: "Complaint No." },
            { key: "title", label: "Details" },
            { key: "dept_name", label: "From Dept." },
            { key: "description", label: "Defect / Issue" },
            { key: "supervisor_name", label: "Supervisor" },
            { key: "status", label: "Status", render: statusBadge },
            { key: "target_date", label: "Target" },
        ],
    },
    supervisorDashboard: {
        title: "Supervisor Dashboard",
        kicker: "Supervisor Review",
        endpoint: "/api/supervisor-complaints",
        listLabel: "Supervision Complaints",
        allowAdd: false,
        allowDelete: false,
        fields: [
            { name: "status", label: "Status", type: "select", choices: supervisorStatuses, defaultValue: "Supervisor Review Submitted" },
            { name: "supervisor_review", label: "Supervisor Review", type: "textarea", className: "full", required: true },
        ],
        columns: [
            { key: "assigned_at", label: "Date" },
            { key: "complaint_no", label: "Complaint No." },
            { key: "title", label: "Details" },
            { key: "dept_name", label: "From Dept." },
            { key: "technical_name", label: "Technical User" },
            { key: "technical_review", label: "Technical Review", render: (row) => row.technical_review || "-" },
            { key: "status", label: "Status", render: statusBadge },
            { key: "target_date", label: "Target" },
        ],
    },
};

const dom = {
    currentUserId: document.querySelector("#current-user-id"),
    todayDate: document.querySelector("#today-date"),
    clockTime: document.querySelector("#clock-time"),
    logoutButton: document.querySelector("#logout-button"),
    menu: document.querySelector("#main-menu"),
    moduleKicker: document.querySelector("#module-kicker"),
    moduleTitle: document.querySelector("#module-title"),
    moduleActions: document.querySelector("#module-actions"),
    summary: document.querySelector("#summary-strip"),
    form: document.querySelector("#form-section"),
    table: document.querySelector("#table-section"),
};

async function init() {
    startClock();
    bindShell();
    const session = await request("/api/session");
    if (!session.authenticated) {
        window.location.href = "/";
        return;
    }
    state.user = session.user;
    dom.currentUserId.value = state.user.user_id;
    renderMenu();
    await refreshOptions();
    await loadModule(state.activeModule);
}

function bindShell() {
    dom.menu.addEventListener("click", async (event) => {
        const button = event.target.closest("button[data-module]");
        if (!button) {
            return;
        }
        state.activeModule = button.dataset.module;
        state.editing = null;
        state.filter = "";
        [...dom.menu.querySelectorAll("button")].forEach((item) => {
            item.classList.toggle("active", item === button);
        });
        await loadModule(state.activeModule);
    });

    dom.logoutButton.addEventListener("click", async () => {
        await fetch("/api/logout", { method: "POST" });
        window.location.href = "/";
    });
}

function renderMenu() {
    const modules = modulesForUser();
    if (!modules.some((item) => item.name === state.activeModule)) {
        state.activeModule = modules[0].name;
    }
    dom.menu.innerHTML = modules.map((item, index) => `
        <button type="button" data-module="${item.name}" class="${item.name === state.activeModule ? "active" : ""}">
            ${index + 1}. ${escapeHtml(item.label)}
        </button>
    `).join("");
}

function modulesForUser() {
    const code = String(state.user?.role_code || "").toUpperCase();
    const isAdmin = ["A", "AD"].includes(code)
        || Number(state.user?.can_manage_users) === 1
        || Number(state.user?.can_manage_masters) === 1;

    if (isAdmin) {
        return [
            { name: "users", label: "User" },
            { name: "employees", label: "Emp." },
            { name: "departments", label: "Dept." },
            { name: "designations", label: "Desig." },
            { name: "roles", label: "Role" },
            { name: "reset", label: "Reset Pwd" },
            { name: "complaints", label: "CMS" },
            { name: "hodDashboard", label: "HOD" },
            { name: "technicalDashboard", label: "Technical" },
            { name: "supervisorDashboard", label: "Supervisor" },
        ];
    }
    if (["H", "HOD"].includes(code)) {
        return [{ name: "hodDashboard", label: "HOD Dashboard" }];
    }
    if (["T", "TECH", "TECHNICAL"].includes(code)) {
        return [{ name: "technicalDashboard", label: "Technical Dashboard" }];
    }
    if (["S", "SUP", "SUPERVISOR"].includes(code)) {
        return [{ name: "supervisorDashboard", label: "Supervisor Dashboard" }];
    }
    return [{ name: "myComplaints", label: "My Complaints" }];
}

function startClock() {
    const tick = () => {
        const now = new Date();
        dom.todayDate.textContent = now.toLocaleDateString(undefined, {
            year: "numeric",
            month: "short",
            day: "2-digit",
        });
        dom.clockTime.textContent = now.toLocaleTimeString(undefined, {
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        });
    };
    tick();
    window.setInterval(tick, 1000);
}

async function refreshOptions() {
    state.options = await request("/api/options");
}

async function loadModule(moduleName) {
    if (moduleName === "reset") {
        renderResetPassword();
        return;
    }

    const def = moduleDefs[moduleName];
    setHeading(def);
    state.data = await request(def.endpoint);
    renderModuleActions(def);
    renderSummary(moduleName, state.data);
    renderForm(def);
    renderTable(def);
}

function setHeading(def) {
    dom.moduleKicker.textContent = def.kicker;
    dom.moduleTitle.textContent = def.title;
}

function renderModuleActions(def) {
    const addButton = def.allowAdd === false || def.showAddButton === false
        ? ""
        : `<button id="add-record" class="primary-button" type="button">Add</button>`;
    const bulkActions = def.bulkImport ? `
        <input id="bulk-upload-file" type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden>
        <button id="download-csv-template" class="secondary-button" type="button">Template</button>
        <button id="upload-csv" class="secondary-button" type="button">Bulk Upload</button>
    ` : "";
    dom.moduleActions.innerHTML = `
        <span class="toast">${escapeHtml(state.notice)}</span>
        ${bulkActions}
        ${addButton}
    `;
    const button = document.querySelector("#add-record");
    if (button) {
        button.addEventListener("click", () => {
            state.editing = null;
            state.notice = "";
            renderForm(def);
        });
    }
    const templateButton = document.querySelector("#download-csv-template");
    if (templateButton) {
        templateButton.addEventListener("click", downloadCsvTemplate);
    }
    const uploadButton = document.querySelector("#upload-csv");
    if (uploadButton) {
        uploadButton.addEventListener("click", () => document.querySelector("#bulk-upload-file").click());
    }
    const fileInput = document.querySelector("#bulk-upload-file");
    if (fileInput) {
        fileInput.addEventListener("change", () => uploadBulkCsv(def, fileInput));
    }
}

function downloadCsvTemplate() {
    const csv = "Depatment,Designation,Employee,Role\n";
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    link.download = "employee-user-import-template.csv";
    link.click();
    URL.revokeObjectURL(link.href);
}

async function uploadBulkCsv(def, input) {
    const file = input.files[0];
    if (!file) {
        return;
    }
    try {
        const isExcel = file.name.toLowerCase().endsWith(".xlsx");
        const payload = { target: state.activeModule, file_name: file.name };
        if (isExcel) {
            const bytes = new Uint8Array(await file.arrayBuffer());
            let binary = "";
            for (let index = 0; index < bytes.length; index += 0x8000) {
                binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
            }
            payload.file_data = btoa(binary);
        } else {
            payload.csv = await file.text();
        }
        const response = await fetch("/api/bulk-import", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
            window.alert(data.error || "CSV import failed");
            return;
        }
        state.notice = `${data.rows_processed} row(s) imported`;
        state.editing = null;
        await refreshOptions();
        await loadModule(def === moduleDefs.users ? "users" : "employees");
    } catch {
        window.alert("Unable to import the CSV file");
    } finally {
        input.value = "";
    }
}

function renderSummary(moduleName, data) {
    if (["complaints", "myComplaints", "hodDashboard", "technicalDashboard", "supervisorDashboard"].includes(moduleName)) {
        const submitted = data.filter((row) => row.status === "Submitted").length;
        const assigned = data.filter((row) => row.status === "Assigned").length;
        const progress = data.filter((row) => row.status === "In Progress").length;
        const closed = data.filter((row) => row.status === "Closed").length;
        dom.summary.innerHTML = [
            summaryItem("Total", data.length),
            summaryItem("Submitted", submitted),
            summaryItem("Assigned", assigned),
            summaryItem("In Progress", progress),
            summaryItem("Closed", closed),
        ].join("");
        return;
    }

    const active = data.filter((row) => Number(row.is_active) === 1).length;
    const inactive = data.length - active;
    const used = data.filter((row) => Number(row.used_flag) === 1).length;
    const updated = data.find((row) => row.updated_at)?.updated_at || "-";

    if (["roles", "departments", "designations"].includes(moduleName)) {
        dom.summary.innerHTML = [
            summaryItem("Total", data.length),
            summaryItem("Active", active),
            summaryItem("Used", used),
            summaryItem("Deleted", inactive),
        ].join("");
        return;
    }

    dom.summary.innerHTML = [
        summaryItem("Total", data.length),
        summaryItem("Active", active),
        summaryItem("Inactive", inactive),
        summaryItem("Modified", updated),
    ].join("");
}

function summaryItem(label, value) {
    return `<div class="summary-item"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`;
}

function renderForm(def) {
    if (def.allowAdd === false && !state.editing) {
        dom.form.innerHTML = "";
        return;
    }
    const mode = state.editing ? "Update" : "Add";
    const fields = def.fields.map((field) => renderField(field)).join("");
    const complaintName = state.editing
        && ["hodDashboard", "technicalDashboard", "supervisorDashboard"].includes(state.activeModule)
        ? `<div class="complaint-context"><span>Complaint</span><strong>${escapeHtml(state.editing.title || state.editing.complaint_no || "-")}</strong></div>`
        : "";
    dom.form.innerHTML = `
        <form id="record-form" class="record-form">
            ${complaintName}
            ${fields}
            <div class="form-actions">
                <span id="form-message" class="form-message"></span>
                <button id="cancel-edit" class="secondary-button" type="button">Clear</button>
                <button class="primary-button" type="submit">${mode}</button>
            </div>
        </form>
    `;

    document.querySelector("#record-form").addEventListener("submit", (event) => saveRecord(event, def));
    document.querySelector("#cancel-edit").addEventListener("click", () => {
        state.editing = null;
        renderForm(def);
    });
}

function renderField(field) {
    if (field.hideWhenEditing && state.editing) {
        return "";
    }
    if (field.name === "is_active" && !state.editing) {
        return "";
    }

    const value = fieldValue(field);
    const required = field.required ? "required" : "";
    const className = field.className ? ` ${field.className}` : "";

    if (field.type === "checkbox") {
        const checked = Number(value) === 1 ? "checked" : "";
        return `
            <label class="check-field">
                <input type="checkbox" name="${field.name}" ${checked}>
                <span>${escapeHtml(field.label)}</span>
            </label>
        `;
    }

    if (field.type === "select") {
        return `
            <div class="field${className}">
                <label for="${field.name}">${escapeHtml(field.label)}</label>
                <select id="${field.name}" name="${field.name}" ${required}>
                    ${renderOptions(field, value)}
                </select>
            </div>
        `;
    }

    if (field.type === "textarea") {
        return `
            <div class="field${className}">
                <label for="${field.name}">${escapeHtml(field.label)}</label>
                <textarea id="${field.name}" name="${field.name}" ${required}>${escapeHtml(value)}</textarea>
            </div>
        `;
    }

    const type = field.type || "text";
    return `
        <div class="field${className}">
            <label for="${field.name}">${escapeHtml(field.label)}</label>
            <input id="${field.name}" name="${field.name}" type="${type}" value="${escapeAttribute(value)}" ${required}>
        </div>
    `;
}

function fieldValue(field) {
    if (state.editing && state.editing[field.name] !== undefined && state.editing[field.name] !== null) {
        return state.editing[field.name];
    }
    if (field.defaultFromUser && state.user) {
        return state.user.id;
    }
    if (field.defaultValue !== undefined) {
        return field.defaultValue;
    }
    return "";
}

function renderOptions(field, value) {
    const empty = `<option value="">Select</option>`;
    if (field.choices) {
        return empty + field.choices.map((choice) => {
            const selected = String(choice) === String(value) ? "selected" : "";
            return `<option value="${escapeAttribute(choice)}" ${selected}>${escapeHtml(choice)}</option>`;
        }).join("");
    }

    const items = state.options[field.options] || [];
    return empty + items.map((item) => {
        const selected = String(item.id) === String(value) ? "selected" : "";
        const label = field.labelFrom ? field.labelFrom(item) : item.name;
        return `<option value="${escapeAttribute(item.id)}" ${selected}>${escapeHtml(label)}</option>`;
    }).join("");
}

async function saveRecord(event, def) {
    event.preventDefault();
    const form = event.currentTarget;
    const message = form.querySelector("#form-message");
    const payload = {};

    def.fields.forEach((field) => {
        if (field.hideWhenEditing && state.editing) {
            return;
        }
        const input = form.elements[field.name];
        if (!input) {
            return;
        }
        if (field.type === "checkbox") {
            payload[field.name] = input.checked ? 1 : 0;
        } else {
            payload[field.name] = input.value.trim();
        }
    });

    if (state.editing) {
        payload.id = state.editing.id;
    }

    const method = state.editing ? "PUT" : "POST";
    message.textContent = "";

    try {
        const response = await fetch(def.endpoint, {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
            message.textContent = data.error || "Save failed";
            return;
        }
        state.notice = state.editing ? "Updated" : "Added";
        state.editing = null;
        await refreshOptions();
        await loadModule(state.activeModule);
        window.setTimeout(() => {
            state.notice = "";
            renderModuleActions(def);
        }, 1600);
    } catch {
        message.textContent = "Unable to save record";
    }
}

function renderTable(def) {
    const rows = filteredRows(state.data);
    dom.table.innerHTML = `
        <div class="table-toolbar">
            <strong>${escapeHtml(def.listLabel)} (${rows.length})</strong>
            <input id="table-search" class="search-box" type="search" placeholder="Search" value="${escapeAttribute(state.filter)}">
        </div>
        <div class="table-wrap">
            ${rows.length ? tableMarkup(def, rows) : `<div class="empty-state">No records found</div>`}
        </div>
    `;

    document.querySelector("#table-search").addEventListener("input", (event) => {
        state.filter = event.target.value;
        renderTable(def);
    });

    dom.table.querySelectorAll("button[data-edit-id]").forEach((button) => {
        button.addEventListener("click", () => {
            const id = Number(button.dataset.editId);
            state.editing = state.data.find((row) => Number(row.id) === id);
            state.notice = "";
            renderForm(def);
            window.scrollTo({ top: 0, behavior: "smooth" });
        });
    });

    dom.table.querySelectorAll("button[data-delete-id]").forEach((button) => {
        button.addEventListener("click", () => deleteRecord(button, def));
    });
}

function tableMarkup(def, rows) {
    const header = def.columns.map((col) => `<th>${escapeHtml(col.label)}</th>`).join("");
    const hasActions = def.allowEdit !== false || def.allowDelete !== false;
    const deleteLabel = def.deleteLabel || "Delete";
    const body = rows.map((row) => `
        <tr>
            ${def.columns.map((col) => `<td>${cellValue(row, col)}</td>`).join("")}
            ${hasActions ? `<td>
                <div class="row-actions">
                    ${def.allowEdit === false ? "" : `<button class="table-action" type="button" data-edit-id="${row.id}">Edit</button>`}
                    ${def.allowDelete === false ? "" : `<button class="table-action danger" type="button" data-delete-id="${row.id}" ${Number(row.is_active) === 0 ? "disabled" : ""}>${deleteLabel}</button>`}
                </div>
            </td>` : ""}
        </tr>
    `).join("");

    return `
        <table>
            <thead>
                <tr>${header}${hasActions ? "<th>Action</th>" : ""}</tr>
            </thead>
            <tbody>${body}</tbody>
        </table>
    `;
}

async function deleteRecord(button, def) {
    const id = Number(button.dataset.deleteId);
    const row = state.data.find((item) => Number(item.id) === id);
    const label = rowLabel(row);
    const actionLabel = def.deleteLabel || "Delete";
    const confirmed = window.confirm(`${actionLabel} ${label}?`);
    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(def.endpoint, {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id }),
        });
        const data = await response.json();
        if (!response.ok) {
            window.alert(data.error || `${actionLabel} failed`);
            return;
        }
        state.notice = actionLabel === "Delete" ? "Deleted" : `${actionLabel}d`;
        state.editing = null;
        await refreshOptions();
        await loadModule(state.activeModule);
        window.setTimeout(() => {
            state.notice = "";
            renderModuleActions(def);
        }, 1600);
    } catch {
        window.alert("Unable to delete record");
    }
}

function cellValue(row, col) {
    if (col.render) {
        return col.render(row);
    }
    const value = row[col.key];
    return escapeHtml(value === null || value === undefined || value === "" ? "-" : value);
}

function filteredRows(rows) {
    const term = state.filter.trim().toLowerCase();
    if (!term) {
        return rows;
    }
    return rows.filter((row) => Object.values(row).join(" ").toLowerCase().includes(term));
}

function renderResetPassword() {
    const users = state.options.resetUsers || [];
    const departments = state.options.allDepartments || [];
    const isAdministrator = String(state.user?.user_id || "").toLowerCase() === "admin";
    dom.moduleKicker.textContent = "Administrator";
    dom.moduleTitle.textContent = "Reset Password";
    dom.moduleActions.innerHTML = `<span class="toast">${escapeHtml(state.notice)}</span>`;
    dom.summary.innerHTML = [
        summaryItem("Users", users.length),
        summaryItem("Active", users.length),
        summaryItem("Module", "Reset"),
        summaryItem("Password", "Updated"),
    ].join("");

    dom.form.innerHTML = `
        <form id="reset-form" class="record-form">
            <div class="field wide">
                <label for="department_id">Department</label>
                <select id="department_id" name="department_id" required>
                    <option value="">Select</option>
                    ${departments.map((department) => `<option value="${department.id}">${escapeHtml(departmentLabel(department))}</option>`).join("")}
                </select>
            </div>
            <div class="field">
                <label for="target_user_id">User</label>
                <select id="target_user_id" name="target_user_id" required disabled>
                    <option value="">Select a department first</option>
                </select>
            </div>
            <div class="form-actions">
                <span id="reset-message" class="form-message"></span>
                <button class="primary-button" type="submit">Reset to Default Password</button>
            </div>
        </form>
        ${isAdministrator ? `
            <form id="admin-password-form" class="record-form">
                <div class="field wide">
                    <label for="old_password">Administrator Password Reset</label>
                    <input id="old_password" name="old_password" type="password" placeholder="Current password" required>
                </div>
                <div class="field">
                    <label for="new_admin_password">New Password</label>
                    <input id="new_admin_password" name="new_admin_password" type="password" required>
                </div>
                <div class="field">
                    <label for="confirm_admin_password">Confirm New Password</label>
                    <input id="confirm_admin_password" name="confirm_admin_password" type="password" required>
                </div>
                <div class="form-actions">
                    <span id="admin-password-message" class="form-message"></span>
                    <button class="primary-button" type="submit">Update Administrator Password</button>
                </div>
            </form>
        ` : ""}
    `;
    dom.table.innerHTML = "";

    document.querySelector("#reset-form").addEventListener("submit", resetPassword);
    document.querySelector("#department_id").addEventListener("change", (event) => {
        renderResetUsers(users, event.target.value);
    });
    document.querySelector("#admin-password-form")?.addEventListener("submit", resetAdministratorPassword);
}

function renderResetUsers(users, departmentId) {
    const select = document.querySelector("#target_user_id");
    const departmentUsers = users.filter((user) => Number(user.department_id) === Number(departmentId));
    select.disabled = !departmentId;
    select.innerHTML = departmentId
        ? `<option value="">Select</option>${departmentUsers.map((user) => `<option value="${user.id}">${escapeHtml(userLabel(user))}</option>`).join("")}`
        : "<option value=\"\">Select a department first</option>";
}

async function resetPassword(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const message = form.querySelector("#reset-message");

    message.textContent = "";
    const payload = {
        department_id: form.elements.department_id.value,
        target_user_id: form.elements.target_user_id.value,
    };

    try {
        const response = await fetch("/api/reset-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
            message.textContent = data.error || "Password reset failed";
            return;
        }
        state.notice = "Password reset to default";
        await refreshOptions();
        renderResetPassword();
        window.setTimeout(() => {
            state.notice = "";
            renderResetPassword();
        }, 1600);
    } catch {
        message.textContent = "Unable to reset password";
    }
}

async function resetAdministratorPassword(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const message = form.querySelector("#admin-password-message");
    const newPassword = form.elements.new_admin_password.value;
    const confirmPassword = form.elements.confirm_admin_password.value;
    message.textContent = "";
    if (newPassword !== confirmPassword) {
        message.textContent = "New passwords do not match";
        return;
    }
    try {
        const response = await fetch("/api/reset-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                action: "admin",
                old_password: form.elements.old_password.value,
                new_password: newPassword,
            }),
        });
        const data = await response.json();
        if (!response.ok) {
            message.textContent = data.error || "Administrator password update failed";
            return;
        }
        state.notice = "Administrator password updated";
        renderResetPassword();
    } catch {
        message.textContent = "Unable to update administrator password";
    }
}

async function request(url) {
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.error || "Request failed");
    }
    return data;
}

function roleLabel(role) {
    return `${role.role_code} - ${role.role_name}`;
}

function departmentLabel(department) {
    return `${department.dept_code} - ${department.dept_name}`;
}

function designationLabel(designation) {
    return `${designation.designation_code} - ${designation.designation_name}`;
}

function employeeLabel(employee) {
    return `${employee.employee_code} - ${employee.employee_name}`;
}

function userLabel(user) {
    return `${user.user_id} - ${user.full_name}`;
}

function rowLabel(row) {
    if (!row) {
        return "record";
    }
    return row.role_name
        || row.dept_name
        || row.designation_name
        || row.employee_name
        || row.full_name
        || row.title
        || row.user_id
        || row.complaint_no
        || "record";
}

function activeBadge(value) {
    return Number(value) === 1
        ? `<span class="badge">Active</span>`
        : `<span class="badge danger">Inactive</span>`;
}

function usedBadge(value) {
    return Number(value) === 1
        ? `<span class="badge info">Used</span>`
        : `<span class="badge">Unused</span>`;
}

function validityText(value) {
    if (!value || String(value).startsWith(infiniteValidity)) {
        return `<span class="badge">Infinite</span>`;
    }
    return escapeHtml(value);
}

function priorityBadge(row) {
    const level = row.priority || "Medium";
    const type = level === "Critical" || level === "High" ? "danger" : level === "Medium" ? "warning" : "info";
    return `<span class="badge ${type}">${escapeHtml(level)}</span>`;
}

function statusBadge(row) {
    const status = row.status || "Open";
    let type = "info";
    if (status === "Closed" || status === "Resolved") {
        type = "";
    }
    if (status === "Open" || status === "Reopened") {
        type = "warning";
    }
    if (status === "In Progress") {
        type = "info";
    }
    return `<span class="badge ${type}">${escapeHtml(status)}</span>`;
}

function permissionBadges(row) {
    const permissions = [];
    if (Number(row.can_manage_users) === 1) {
        permissions.push("Users");
    }
    if (Number(row.can_manage_masters) === 1) {
        permissions.push("Masters");
    }
    if (Number(row.can_create_masters) === 1) {
        permissions.push("Create Masters");
    }
    if (Number(row.can_update_masters) === 1) {
        permissions.push("Update Masters");
    }
    if (Number(row.can_view_masters) === 1) {
        permissions.push("View Masters");
    }
    if (Number(row.can_reset_own_password) === 1) {
        permissions.push("Self Reset");
    }
    if (Number(row.can_manage_complaints) === 1) {
        permissions.push("CMS");
    }
    return permissions.length
        ? permissions.map((item) => `<span class="badge info">${escapeHtml(item)}</span>`).join(" ")
        : `<span class="badge danger">None</span>`;
}

function escapeHtml(value) {
    return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function escapeAttribute(value) {
    return escapeHtml(value);
}

init().catch(() => {
    window.location.href = "/";
});
