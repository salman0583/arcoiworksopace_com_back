# ARCO IT HUB — PHASE 4: ASSET MANAGEMENT MANUAL TESTING RUNBOOK

**Target Module:** Phase 4 — IT Asset Management & Ticket Integration  
**Project Path:** `C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub`  
**Database:** Local Windows MySQL Server 9.1 (`127.0.0.1:3306`, DB: `arco_it_hub`)  
**Frontend:** React 18 + TypeScript + Vite (`http://localhost:5173`)  
**Backend:** Django 4.2 REST Framework (`http://127.0.0.1:8000`)

---

## TABLE OF CONTENTS
1. [Pre-Testing Setup & Verification](#1-pre-testing-setup--verification)
2. [Demo User Personas & Test Credentials](#2-demo-user-personas--test-credentials)
3. [End-to-End Master Lifecycle Walkthrough (Real-World Scenario)](#3-end-to-end-master-lifecycle-walkthrough)
4. [Role Testing: Employee (My Assets Portal)](#4-role-testing-employee)
5. [Role Testing: IT Support (Directory & Ticket Diagnostics)](#5-role-testing-it-support)
6. [Role Testing: IT Admin (Full Asset Administration)](#6-role-testing-it-admin)
7. [Role Testing: Super Admin](#7-role-testing-super-admin)
8. [Asset Directory: Search, Filters & Pagination](#8-asset-directory-search-filters--pagination)
9. [Warranty Tracking & Lifecycle Status Transitions](#9-warranty-tracking--lifecycle-status-transitions)
10. [Ticket ↔ Asset Association Testing](#10-ticket--asset-association-testing)
11. [Audit Logs & In-App Notification Integration](#11-audit-logs--in-app-notification-integration)
12. [Security, Privacy & Direct URL Protection](#12-security-privacy--direct-url-protection)
13. [Database Verification Queries (MySQL Workbench)](#13-database-verification-queries)
14. [Master Verification Test Execution Tables](#14-master-verification-test-execution-tables)
15. [Go / No-Go Checklist Before Next Phase](#15-go--no-go-checklist-before-next-phase)

---

## 1. PRE-TESTING SETUP & VERIFICATION

### 1.1 Start Backend Development Server
Open PowerShell Terminal 1:
```powershell
cd C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub\backend
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
python manage.py runserver
```
**Expected Output:**
```text
System check identified no issues (0 silenced).
Starting development server at http://127.0.0.1:8000/
```

### 1.2 Start Frontend Development Server
Open PowerShell Terminal 2:
```powershell
cd C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub\frontend
npm run dev
```
**Expected Output:**
```text
➜  Local:   http://localhost:5173/
```

---

## 2. DEMO USER PERSONAS & TEST CREDENTIALS

| Role | Email | Password | Linked Employee Profile | Seeded Assigned Assets |
| :--- | :--- | :--- | :--- | :--- |
| **Employee** | `employee@arcofintech.com` | `Employee@123!` | Kevin Wilson (`EMP015`) | `ARCO-LAP-001`, `ARCO-MON-001`, `ARCO-ACC-002` |
| **IT Support** | `support@arcofintech.com` | `Support@123!` | Lisa Anderson (`EMP006`) | `ARCO-ACC-001` |
| **IT Admin** | `itadmin@arcofintech.com` | `Admin@123!` | David Kumar (`EMP005`) | `ARCO-LAP-003` |
| **Super Admin** | `admin@arcofintech.com` | `Admin@123!` | System Super Admin | — |

---

## 3. END-TO-END MASTER LIFECYCLE WALKTHROUGH

This end-to-end scenario tests the complete real-world asset lifecycle across **IT Admin**, **Employee**, and **IT Support**.

```
  [IT Admin]           [Employee]             [IT Support]            [IT Admin]
Create Asset        Acknowledge Device     Open Ticket & Diagnose   Change Status to
 & Assign to         & Link to Ticket       Linked Asset Specs       In Repair, then
  Employee            "Wi-Fi Broken"         on Ticket Detail         Return/Reassign
```

### Step 1: IT Admin Creates Available Asset
1. Log in as `itadmin@arcofintech.com` (Chrome Incognito).
2. Click **Assets** in sidebar (`http://localhost:5173/assets`).
3. Click **+ Add Asset** button (top right).
4. Fill in:
   - **Asset Tag**: `ARCO-LAP-020`
   - **Asset Type**: `Laptop`
   - **Name**: `Dell Latitude 5440 (New Engineering)`
   - **Manufacturer**: `Dell`
   - **Model**: `Latitude 5440`
   - **Serial Number**: `DL5440-DEMO-99`
   - **Initial Status**: `Available`
   - **Condition**: `New`
   - **Location**: `Dubai Office`
   - **Purchase Price**: `1450.00`
   - **Warranty End Date**: Any future date (e.g. 1 year ahead).
5. Click **Save Asset**.
6. **Verify:**
   - Asset `ARCO-LAP-020` appears in list with status `Available` (green badge) and condition `New`.
   - Audit Log records: `David Kumar performed Asset Created on Asset ARCO-LAP-020`.

### Step 2: IT Admin Assigns Asset to Employee
1. Click on `ARCO-LAP-020` to open its detail page (`/assets/{id}`).
2. In the right column **Asset Operations** panel, click **Assign to Employee**.
3. Select `Kevin Wilson (EMP015) — IT`.
4. Initial condition: `New`.
5. Notes: `Issued with standard dual charger and USB-C adapter.`
6. Click **Confirm Assignment**.
7. **Verify:**
   - Asset status transitions to `Assigned` (blue badge).
   - Assignee card displays **Kevin Wilson (EMP015)**.
   - Acknowledgement status shows: `Pending Receipt`.
   - Assignment History displays: `Assigned to: Kevin Wilson (EMP015)`.
   - In-app notification sent to Kevin Wilson: `Asset Assigned: ARCO-LAP-020`.

### Step 3: Employee Views "My Assets" & Acknowledges Receipt
1. Log in as `employee@arcofintech.com` (Chrome Regular window).
2. Click **My Assets** in sidebar (`/my-assets`).
3. **Verify:**
   - `ARCO-LAP-020` appears in the list.
   - Amber banner indicates: *"Action required: Please verify that you have received this equipment."*
4. Click **Acknowledge Receipt**.
5. **Verify:**
   - Green confirmation appears: `✓ Receipt Confirmed by you on [Date]`.
   - Audit log records: `Employee Kevin Wilson acknowledged receipt of ARCO-LAP-020`.

### Step 4: Employee Raises IT Ticket Linked to Asset
1. On `ARCO-LAP-020` inside **My Assets**, click **Report Issue with Device**.
2. Automatically navigates to `/tickets/create?asset_id={id}`.
3. Verify the **Associated Equipment / Asset** dropdown is pre-selected with `ARCO-LAP-020 — Dell Latitude 5440`.
4. Subject: `Laptop Wi-Fi adapter disconnects intermittently`
5. Description: `Every 20 minutes the Wi-Fi card resets and drops corporate network connection.`
6. Priority: `High`
7. Click **Submit Ticket**.
8. **Verify:** Redirects to `/tickets/{id}`.

### Step 5: IT Support Inspects Ticket & Linked Asset
1. Log in as `support@arcofintech.com` (Microsoft Edge).
2. Open the ticket from the queue (`/tickets/{id}`).
3. **Verify Right Column:**
   - An **Associated Asset** card is displayed showing:
     - Asset Tag: `ARCO-LAP-020`
     - Device: `Dell Latitude 5440`
     - Serial: `DL5440-DEMO-99`
     - Type: `Laptop`
     - Status: `Assigned`
4. Click **View Asset →** button:
   - Navigates directly to `/assets/{asset_id}`.
   - IT Support can inspect warranty, specifications, and previous custody.
   - Notice: IT Support cannot assign/return/retire assets (buttons are not rendered).

### Step 6: Hardware Defect $\rightarrow$ IT Admin Sets "In Repair"
1. Switch to IT Admin (Chrome Incognito).
2. On `/assets/{asset_id}`, click **Change Status / Condition**.
3. Select Target Status: `In Repair`.
4. Reason notes: `Sent to authorized Dell service center for Wi-Fi module replacement.`
5. Click **Confirm Status Change**.
6. **Verify:** Status changes to `In Repair` (amber badge).

### Step 7: Asset Return & Custody Trail
1. Once repaired, IT Admin clicks **Return Equipment**.
2. Condition: `Good (Ready for re-issuance)`.
3. Destination Status: `Available (Put back into inventory pool)`.
4. Notes: `Wi-Fi card replaced by vendor under warranty. Stress test passed.`
5. Click **Process Return**.
6. **Verify:**
   - Asset is unassigned from Kevin Wilson.
   - Status is `Available`.
   - Custody History displays both events:
     1. `Returned from: Kevin Wilson (EMP015)`
     2. `Assigned to: Kevin Wilson (EMP015)`
   - Complete lifecycle history is permanently preserved!

---

## 4. ROLE TESTING: EMPLOYEE

### 4.1 Navigation & Visibility
- [ ] Log in as `employee@arcofintech.com`.
- [ ] Sidebar contains `My Assets` (with laptop icon).
- [ ] Sidebar **MUST NOT** contain master `Assets` directory link.
- [ ] Sidebar **MUST NOT** contain `Audit Logs` or `Employees`.

### 4.2 My Assets Page (`/my-assets`)
- [ ] Displays all assets assigned to Kevin Wilson (`ARCO-LAP-001`, `ARCO-MON-001`, etc.).
- [ ] Does **NOT** display Sarah Lee's MacBook Pro (`ARCO-LAP-002`) or David Kumar's ThinkPad (`ARCO-LAP-003`).
- [ ] Shows Asset Tag, Device Name, Model, Serial Number, Status, Condition, Assigned Date, Warranty.
- [ ] Displays **Acknowledge Receipt** button for unacknowledged devices (`ARCO-ACC-002`).
- [ ] Clicking Acknowledge updates state to `✓ Receipt Confirmed`.
- [ ] Displays **Report Issue with Device** button which pre-selects the device on ticket creation.

### 4.3 Unauthorized Employee Access Attempts
- [ ] Navigate directly to `http://localhost:5173/assets` in browser URL bar:
  - **Expected:** Instantly redirected to `/dashboard`.
- [ ] Navigate directly to an asset assigned to someone else (e.g. `http://localhost:5173/assets/2`):
  - **Expected:** Error screen *"You do not have permission to view this asset."* with Back button.
- [ ] Attempt POST to `/api/v1/assets/` via DevTools console:
  - **Expected:** Backend returns `HTTP 403 Forbidden`.

---

## 5. ROLE TESTING: IT SUPPORT

### 5.1 Navigation & Asset Directory Access
- [ ] Log in as `support@arcofintech.com`.
- [ ] Sidebar contains `Assets` link (`/assets`).
- [ ] Can view full asset inventory directory table.
- [ ] Can search, filter by type, status, condition, and warranty.
- [ ] Can click on any asset to view its specifications, warranty, and custody history.

### 5.2 Administrative Restrictions
- [ ] On `/assets`, **"+ Add Asset" button MUST NOT be visible**.
- [ ] On `/assets/{id}`, the **Asset Operations** panel (Assign, Return, Change Status, Edit) **MUST NOT be visible**.
- [ ] Direct API test: Calling `POST /api/v1/assets/1/assign/`:
  - **Expected:** Backend returns `HTTP 403 Forbidden`.
- [ ] Direct API test: Calling `PATCH /api/v1/assets/1/`:
  - **Expected:** Backend returns `HTTP 403 Forbidden`.

---

## 6. ROLE TESTING: IT ADMIN

### 6.1 Full Asset Lifecycle Controls
- [ ] Log in as `itadmin@arcofintech.com`.
- [ ] Can view full Asset directory (`/assets`).
- [ ] Can create assets via **+ Add Asset** modal.
- [ ] Can edit asset specifications via **Edit Asset** modal.
- [ ] Can assign available assets to active employees via **Assign Asset** modal.
- [ ] Can process asset returns with condition and destination status via **Return Asset** modal.
- [ ] Can change status (In Repair, Damaged, Lost, Retired, Disposed) with audit notes.
- [ ] Destructive statuses (`Retired`, `Disposed`) show red warning dialog and automatically unassign current employee.

### 6.2 IT Admin Dashboard Integration
- [ ] Open `/dashboard`.
- [ ] Locate the **Asset Inventory Overview** widget above the Recent Activity feed.
- [ ] Verify 5 summary metrics:
  - **Total Devices**
  - **Assigned**
  - **Available**
  - **In Repair**
  - **Warranty Expiring**
- [ ] Click **Manage Assets →** navigates to `/assets`.

---

## 7. ROLE TESTING: SUPER ADMIN

- [ ] Log in as `admin@arcofintech.com`.
- [ ] Possesses all IT Admin capabilities.
- [ ] Can assign, return, edit, retire, and dispose any asset.
- [ ] Can view all audit logs and system activity feeds.

---

## 8. ASSET DIRECTORY: SEARCH, FILTERS & PAGINATION

Open `/assets` as IT Admin or IT Support:

### 8.1 Status Tabs
- [ ] Click **Available** $\rightarrow$ table shows only available devices (`ARCO-LAP-004`, `ARCO-MON-002`, `ARCO-PRN-001`).
- [ ] Click **Assigned** $\rightarrow$ table shows only currently assigned devices.
- [ ] Click **In Repair** $\rightarrow$ table shows only devices in repair (`ARCO-LAP-005`).
- [ ] Click **Retired / Disposed** $\rightarrow$ table shows decommissioned assets (`ARCO-LAP-099`).
- [ ] Click **All Assets** $\rightarrow$ table shows all records.

### 8.2 Search & Dropdown Filters
- [ ] Type `Latitude` in search bar $\rightarrow$ filters to Dell Latitude laptops.
- [ ] Type `DL5440` in search bar $\rightarrow$ searches serial numbers.
- [ ] Select Asset Type `Monitor` $\rightarrow$ shows only external displays.
- [ ] Select Warranty `Expiring Soon` $\rightarrow$ shows `ARCO-LAP-003` (expiring in 15 days).
- [ ] Select Warranty `Expired` $\rightarrow$ shows `ARCO-LAP-005` and `ARCO-LAP-099`.
- [ ] Click **Reset Filters** $\rightarrow$ clears all inputs back to default view.

### 8.3 Pagination Testing
- [ ] With 11+ seeded assets and `PAGE_SIZE = 10`:
  - **Page 1**: Displays items 1–10. Prev button disabled. Next button enabled.
  - Footer text: `Showing 1–10 of 11 assets · Page 1 of 2`.
  - Click **Next**:
    - Network request: `GET /api/v1/assets/?page=2&page_size=10`.
    - Returns **`200 OK`** (No 404 error!).
    - Displays item 11. Prev button enabled. Next button disabled.
    - Footer text: `Showing 11–11 of 11 assets · Page 2 of 2`.

---

## 9. WARRANTY TRACKING & LIFECYCLE STATUS TRANSITIONS

| State | Rule | Visual Badge | Where to Test |
| :--- | :--- | :--- | :--- |
| **Active** | End date > Today + 30 days | Green `✓ Active` | `ARCO-LAP-001` (Dell 5440) |
| **Expiring Soon** | Today $\le$ End date $\le$ Today + 30 days | Amber `⏰ Expiring Soon` | `ARCO-LAP-003` (ThinkPad T14s) |
| **Expired** | End date < Today | Red `✕ Expired` | `ARCO-LAP-005` (In repair laptop) |
| **No Warranty** | No end date provided | Gray `None` | Any peripheral without warranty |

---

## 10. TICKET ↔ ASSET ASSOCIATION TESTING

1. **Create Ticket as Employee:**
   - Open `/tickets/create`.
   - In **Associated Equipment / Asset** dropdown, observe only your assigned devices appear.
   - Select `ARCO-LAP-001`.
   - Submit ticket.
2. **Ticket Detail Verification:**
   - Open ticket `/tickets/{id}`.
   - Right column shows **Associated Asset** card with specs, serial, and status.
   - As IT Support/Admin, clicking **View Asset →** navigates to `/assets/{id}`.
   - On `/assets/{id}`, the **Linked Support Tickets** card lists this ticket.
3. **Cross-Employee Validation:**
   - Attempt to raise a ticket with an asset ID assigned to another employee via API.
   - **Expected:** API rejects with `400 Bad Request: "You can only link assets currently assigned to you."`

---

## 11. AUDIT LOGS & IN-APP NOTIFICATION INTEGRATION

### 11.1 Audit Logs (`/audit`)
Verify the following actions produce entries in `/audit`:
- [ ] `Asset Created` (Actor: IT Admin, Target: Asset Tag)
- [ ] `Asset Updated` (Actor: IT Admin, Target: Asset Tag)
- [ ] `Asset Assigned` (Actor: IT Admin, Description: `Assigned ARCO-LAP-001 to Kevin Wilson (EMP015)`)
- [ ] `Asset Returned` (Actor: IT Admin, Description: `Returned from Kevin Wilson. Condition: good.`)
- [ ] `Asset Status Changed` (Actor: IT Admin, Target: Asset Tag)
- [ ] `Asset Acknowledged` (Actor: Employee, Target: Asset Tag)

### 11.2 In-App Notifications
- [ ] When IT Admin assigns an asset to an employee, the employee's header bell counter increments by 1.
- [ ] Popover displays: `Asset Assigned: ARCO-LAP-001`.
- [ ] Clicking notification navigates to `/my-assets`.

---

## 12. SECURITY, PRIVACY & DIRECT URL PROTECTION

| Scenario | Tested Action | Expected Result | HTTP Status |
| :--- | :--- | :--- | :--- |
| **Employee** | Open `/assets` in URL bar | Redirects to `/dashboard` | `403` |
| **Employee** | Open another user's asset `/assets/2` | Error banner displayed | `403` |
| **Employee** | POST `/api/v1/assets/` | Denied | `403 Forbidden` |
| **Employee** | POST `/api/v1/assets/1/assign/` | Denied | `403 Forbidden` |
| **Employee** | POST `/api/v1/assets/2/acknowledge/` (Not own device) | Denied | `403 Forbidden` |
| **IT Support** | POST `/api/v1/assets/` | Denied | `403 Forbidden` |
| **IT Support** | POST `/api/v1/assets/1/assign/` | Denied | `403 Forbidden` |
| **Unauthenticated** | Open `/assets` | Redirects to `/login` | `401 Unauthorized` |

---

## 13. DATABASE VERIFICATION QUERIES

Run in MySQL Workbench:

```sql
USE arco_it_hub;

-- 1. Verify Seeded Asset Types
SELECT id, name, icon, is_active, created_at FROM assets_assettype;

-- 2. Verify Seeded Assets with Assignees
SELECT 
    a.asset_tag, 
    a.name, 
    t.name AS type_name, 
    a.manufacturer, 
    a.model, 
    a.serial_number, 
    a.status, 
    a.condition, 
    e.full_name AS assigned_to,
    a.is_acknowledged,
    a.warranty_end_date
FROM assets_asset a
JOIN assets_assettype t ON a.asset_type_id = t.id
LEFT JOIN employees_employee e ON a.assigned_to_id = e.id
ORDER BY a.asset_tag;

-- 3. Verify Permanent Assignment History
SELECT 
    h.id, 
    a.asset_tag, 
    e.full_name AS employee, 
    h.action, 
    h.assigned_date, 
    h.return_date, 
    h.condition_on_assignment, 
    h.condition_on_return,
    u.email AS performed_by
FROM assets_assetassignmenthistory h
JOIN assets_asset a ON h.asset_id = a.id
JOIN employees_employee e ON h.employee_id = e.id
LEFT JOIN accounts_user u ON h.performed_by_id = u.id
ORDER BY h.id DESC;

-- 4. Verify Tickets Linked to Assets
SELECT 
    tk.ticket_number, 
    tk.subject, 
    tk.status, 
    a.asset_tag, 
    a.name AS asset_name, 
    u.email AS requester
FROM tickets_ticket tk
LEFT JOIN assets_asset a ON tk.asset_id = a.id
JOIN accounts_user u ON tk.requester_id = u.id
WHERE tk.asset_id IS NOT NULL;

-- 5. Verify Asset Audit Logs
SELECT timestamp, actor_name, action, target_type, target_id, description
FROM core_auditlog
WHERE target_type = 'Asset'
ORDER BY id DESC LIMIT 10;
```

---

## 14. MASTER VERIFICATION TEST EXECUTION TABLES

### Table 1: Asset Lifecycle & CRUD Operations
| Test ID | Test Description | Role | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **AST-01** | Create Asset with valid data | IT Admin | Asset created, audit log generated | PASS / FAIL |
| **AST-02** | Duplicate Asset Tag validation | IT Admin | Form error: "Asset Tag already in use" | PASS / FAIL |
| **AST-03** | Edit Asset details | IT Admin | Updates persist, audit log generated | PASS / FAIL |
| **AST-04** | Assign available asset | IT Admin | Status $\rightarrow$ Assigned, notification sent | PASS / FAIL |
| **AST-05** | Double assign prevention | IT Admin | Error: "Asset already assigned" | PASS / FAIL |
| **AST-06** | Return assigned asset | IT Admin | Status $\rightarrow$ Available, history updated | PASS / FAIL |
| **AST-07** | Mark asset In Repair | IT Admin | Status $\rightarrow$ In Repair, activity logged | PASS / FAIL |
| **AST-08** | Decommission / Retire asset | IT Admin | Warning shown, auto-unassigned | PASS / FAIL |

### Table 2: User Portals & Ticket Integration
| Test ID | Test Description | Role | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **PORT-01**| View My Assets | Employee | Only assigned assets visible | PASS / FAIL |
| **PORT-02**| Cross-employee privacy | Employee | Cannot see other employees' devices | PASS / FAIL |
| **PORT-03**| Acknowledge device receipt | Employee | Receipt confirmed, audit logged | PASS / FAIL |
| **PORT-04**| Link asset during ticket creation | Employee | Asset dropdown lists assigned devices | PASS / FAIL |
| **PORT-05**| View linked asset on Ticket Detail | IT Support | Associated Asset card displayed | PASS / FAIL |
| **PORT-06**| View Asset details from ticket link | IT Support | Navigates to `/assets/{id}` (read-only) | PASS / FAIL |
| **PORT-07**| Dashboard Asset Overview widget | IT Admin | 5 summary counts match database | PASS / FAIL |
| **PORT-08**| Directory Pagination (Page 2) | IT Staff | Page 2 returns HTTP 200 OK (No 404) | PASS / FAIL |

---

## 15. GO / NO-GO CHECKLIST BEFORE NEXT PHASE

- [ ] All 87 automated tests pass (`python manage.py test`).
- [ ] Frontend builds with 0 errors (`npm run build`).
- [ ] Asset Tag uniqueness is enforced.
- [ ] Employees can only access `/my-assets` and cannot view all company assets.
- [ ] IT Support has read-only access to `/assets` and cannot dispatch/retire devices.
- [ ] IT Admin and Super Admin have full operational controls.
- [ ] Custody history is permanently preserved on asset returns and reassignments.
- [ ] Tickets can be linked to assets without breaking existing ticket workflows.
- [ ] Associated Asset information is visible on Ticket Detail for technicians.
- [ ] In-app notification is received when an asset is assigned to an employee.
- [ ] Audit logs record all major asset lifecycle events.
- [ ] No unhandled JavaScript console errors in DevTools.
- [ ] No unhandled 500 server errors in Django terminal.

---
**PHASE 4 ASSET MANAGEMENT STATUS:** `[ APPROVED / ACTION REQUIRED ]`  
*(Sign off here after completing manual verification)*
