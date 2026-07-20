# KFL CMS

Complaint System Management app for KFL.

## Run

```powershell
python -B app.py
```

Open:

```text
http://127.0.0.1:8000
```

Default login:

```text
User ID: admin
Password: admin123
```

Workflow demo logins:

```text
General User: user / user123
HOD: hod / hod123
Technical: tech / tech123
Supervisor: supervisor / sup123
```

## Pages

- Login page with KFL logo, User ID, Password, and Login button.
- Administrator page with User, Emp., Dept., Desig., Role, Reset Pwd, and CMS modules.
- Role-based dashboards for General User, HOD, Technical Person, and Supervisor.
- Add, edit, and update workflows for master data and complaints.
- Delete workflow from each table action column.
- Password reset workflow for users.

## Complaint Workflow

1. General User logs in and submits a complaint from `My Complaints`.
2. The complaint is visible to the HOD of the selected department.
3. HOD opens `HOD Dashboard` and assigns a Technical Person and Supervisor.
4. Technical Person logs in and updates `Technical Dashboard` with technical review/report.
5. Supervisor logs in and updates `Supervisor Dashboard` with supervisor review and can close the complaint.
6. General User can see the final status and reviews in `My Complaints`.

## How To Use Add, Update, Delete

1. Login with the administrator account.
2. Select a module from the left menu, such as Role, Dept., Desig., User, Emp., or CMS.
3. To add a record, fill the form and click `Add`.
4. To update a record, click `Edit` in the table, change the form values, then click `Update`.
5. To delete a record, click `Delete` in the table and confirm.

Role, Department, and Designation records use soft delete. That means the row stays in SQL for history, `is_active` becomes `0`, and `valid_to` becomes the delete date. Active rows have infinite validity through `valid_to = 9999-12-31`.

The `used_flag` column is maintained automatically. It becomes `1` when a master record is already referenced by another table, for example a role used by a user, a department used by an employee or complaint, or a designation used by an employee.

Role codes support history. The same `role_code` can exist more than once as old inactive rows, but only one active row for a code is allowed at a time. To reuse a role code such as `U`, delete or deactivate the old active `U` row first, then add the new active `U`.

## SQL Tables

The schema is in `database/schema.sql`.

- `role_master`
- `department_master`
- `designation_master`
- `employee_master`
- `user_master`
- `complaint_master`
- `complaint_history`

Role, Department, and Designation include:

- `used_flag`
- `valid_from`
- `valid_to`
- `created_at`
- `created_by`
- `modified_by`
- `modified_at`

Complaint workflow fields include:

- `hod_user_id`
- `technical_user_id`
- `supervisor_user_id`
- `assigned_by_user_id`
- `assigned_at`
- `target_date`
- `hod_remarks`
- `technical_review`
- `supervisor_review`

The app first tries to create `database/kfl_cms.db`. If the OneDrive folder blocks SQLite writes, it automatically uses a fallback database under the system temp folder and prints that path in the terminal.
