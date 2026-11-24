# ARCO IT HUB — COMPLETE MANUAL TESTING GUIDE & RUNBOOK
**Target Application:** ARCO IT HUB (Phase 1 Foundation + Phase 2 Ticketing + Phase 3 Light Admin & Stabilization)  
**Project Path:** `C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub`  
**Database:** Local Windows MySQL Server 9.1 (`127.0.0.1:3306`, DB: `arco_it_hub`)  
**Frontend:** React 18 + TypeScript + Vite (`http://localhost:5173`)  
**Backend:** Django 4.2 REST Framework (`http://127.0.0.1:8000`)

---

## TABLE OF CONTENTS
1. [Pre-Testing Setup & Verification](#1-pre-testing-setup--verification)
2. [Demo Credentials & Persona Summary](#2-demo-credentials--persona-summary)
3. [Role Permissions Matrix & Boundaries](#3-role-permissions-matrix--boundaries)
4. [Role Testing: Employee](#4-role-testing-employee)
5. [Role Testing: IT Support](#5-role-testing-it-support)
6. [Role Testing: IT Admin](#6-role-testing-it-admin)
7. [Role Testing: Super Admin](#7-role-testing-super-admin)
8. [End-to-End Real-World Ticket Lifecycle Test](#8-end-to-end-real-world-ticket-lifecycle-test)
9. [In-App Notifications Testing](#9-in-app-notifications-testing)
10. [System Audit Logs Testing](#10-system-audit-logs-testing)
11. [Employee Directory & Pagination Deep Dive](#11-employee-directory--pagination-deep-dive)
12. [Security & Direct URL Permission Testing](#12-security--direct-url-permission-testing)
13. [File Attachments Testing](#13-file-attachments-testing)
14. [Error Handling & Edge Cases](#14-error-handling--edge-cases)
15. [Browser DevTools Inspection Guide](#15-browser-devtools-inspection-guide)
16. [Backend Console & File Logging Guide](#16-backend-console--file-logging-guide)
17. [Database Verification (MySQL Workbench Queries)](#17-database-verification-mysql-workbench-queries)
18. [UI/UX Checklist](#18-uiux-checklist)
19. [Browser Refresh & Session Persistence Testing](#19-browser-refresh--session-persistence-testing)
20. [Multi-User Real-Time Workflow Setup](#20-multi-user-real-time-workflow-setup)
21. [Cross-Module Data Consistency Tests](#21-cross-module-data-consistency-tests)
22. [Manual Test Execution Tables (Test Cases)](#22-manual-test-execution-tables)
23. [Reusable Bug Report Template](#23-reusable-bug-report-template)
24. [Master Verification Matrix](#24-master-verification-matrix)
25. [Final Go / No-Go Checklist](#25-final-go--no-go-checklist)

---

## 1. PRE-TESTING SETUP & VERIFICATION

### 1.1 Prerequisites
- MySQL 9.1 Server running on Windows Service (`localhost:3306`).
- MySQL Workbench connected to `arco_it_hub`.

### 1.2 Start Backend Development Server
Open PowerShell Terminal 1:
```powershell
cd C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub\backend
# Activate virtual environment
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\venv\Scripts\Activate.ps1
# Start Django Server
python manage.py runserver
```
**Expected Output:**
```
System check identified no issues (0 silenced).
Django version 4.2.16, using settings 'arco_hub.settings'
Starting development server at http://127.0.0.1:8000/
Quit the server with CTRL-BREAK.
```

### 1.3 Start Frontend Development Server
Open PowerShell Terminal 2:
```powershell
cd C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub\frontend
npm run dev
```
**Expected Output:**
```
  VITE v5.4.21  ready in ~300 ms

  ➜  Local:   http://localhost:5173/
```

---

## 2. DEMO CREDENTIALS & PERSONA SUMMARY

| Persona | Email | Password | Role Key | Linked Employee Profile |
| :--- | :--- | :--- | :--- | :--- |
| **Employee** | `employee@arcofintech.com` | `Employee@123!` | `employee` | Kevin Wilson (`EMP015`) |
| **IT Support** | `support@arcofintech.com` | `Support@123!` | `it_support` | Lisa Anderson (`EMP006`) |
| **IT Admin** | `itadmin@arcofintech.com` | `Admin@123!` | `it_admin` | David Kumar (`EMP005`) |
| **Super Admin** | `admin@arcofintech.com` | `Admin@123!` | `super_admin` | System Admin |

---

## 3. ROLE PERMISSIONS MATRIX & BOUNDARIES

| Capability / Resource | Employee | IT Support | IT Admin | Super Admin | Code Implementation Source |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Dashboard** | ✅ (My Stats) | ✅ (Assigned Stats) | ✅ (All IT Stats) | ✅ (All IT Stats) | `apps.core.views.DashboardStatsView` |
| **Create Ticket** | ✅ | ✅ | ✅ | ✅ | `apps.tickets.views.TicketListCreateView` |
| **View My Tickets** | ✅ | ✅ | ✅ | ✅ | `requester=request.user` |
| **View All Tickets Queue** | ❌ (Blocked) | ✅ | ✅ | ✅ | `apps.tickets.permissions.IsITStaff` |
| **View Another Employee's Ticket** | ❌ (403/Redirect) | ✅ | ✅ | ✅ | `apps.tickets.permissions.CanViewTicket` |
| **Ticket Status Change** | ❌ | ✅ | ✅ | ✅ | `apps.tickets.views.ChangeStatusView` |
| **Ticket Resolve** | ❌ | ✅ | ✅ | ✅ | `apps.tickets.views.ResolveTicketView` |
| **Ticket Close** | ❌ | ❌ (Backend 403) | ✅ | ✅ | `apps.tickets.views.CloseTicketView` |
| **Assign / Reassign / Unassign** | ❌ | ❌ (Hidden + 403) | ✅ | ✅ | `apps.tickets.views.AssignTicketView` |
| **Add Public Comment** | ✅ | ✅ | ✅ | ✅ | `apps.tickets.views.TicketCommentListCreateView` |
| **Add / View Internal Notes** | ❌ (Hidden + Filtered) | ✅ | ✅ | ✅ | `comment_type='internal'` filter |
| **Upload Attachment** | ✅ | ✅ | ✅ | ✅ | `apps.tickets.views.TicketAttachmentUploadView` |
| **Download Attachment** | ✅ (Own ticket) | ✅ (Any ticket) | ✅ (Any ticket) | ✅ (Any ticket) | `apps.tickets.views.TicketAttachmentDownloadView` |
| **Employee Directory View** | ❌ (403/Redirect) | ✅ (Read-only) | ✅ | ✅ | `apps.accounts.permissions.IsITSupportOrAbove` |
| **Add / Edit Employee** | ❌ | ❌ (Hidden + 403) | ✅ | ✅ | `apps.accounts.permissions.IsITAdminOrAbove` |
| **Audit Logs Page (`/audit`)** | ❌ (403/Redirect) | ❌ (403/Redirect) | ✅ | ✅ | `apps.accounts.permissions.IsITAdminOrAbove` |
| **Notification Bell** | ✅ | ✅ | ✅ | ✅ | `apps.core.views.NotificationListView` |
| **Standalone Profile Page** | ❌ | ❌ | ❌ | ❌ | **NOT IMPLEMENTED** (Profile in Header/Sidebar) |
| **Asset / Software / Vendors / KB** | ❌ | ❌ | ❌ | ❌ | **NOT IMPLEMENTED — DO NOT TEST** |

---

## 4. ROLE TESTING: EMPLOYEE

### 4.1 Login & Identity
1. Navigate to `http://localhost:5173/login`.
2. Log in as `employee@arcofintech.com` / `Employee@123!`.
3. **Verify Header**: Shows `Kevin Wilson` with `Employee` badge and avatar initials `KW`.
4. **Verify Sidebar**:
   - Contains: `Dashboard`, `My Tickets`.
   - **MUST NOT CONTAIN**: `Employees`, `Audit Logs`, `Assets`, `Software`, `Vendors`, `Knowledge Base`.

### 4.2 Dashboard Verification
1. Click `Dashboard` (`/dashboard`).
2. Verify 3 metric cards:
   - **My Open Tickets**: Real count of tickets in `new` or `open` created by Kevin Wilson.
   - **In Progress**: Real count of tickets in `in_progress`, `waiting_for_user`, `waiting_for_vendor`.
   - **Resolved Tickets**: Real count of tickets in `resolved` or `closed`.
3. Verify **"My Recent Tickets"** table:
   - Displays tickets created by Kevin Wilson only.
   - Shows: `Ticket #`, `Subject`, `Category`, `Priority`, `Status`, `Assigned To`.
4. Click **"New Ticket"** button $\rightarrow$ redirects to `/tickets/create`.

### 4.3 Ticket Creation & Validation
1. Open `/tickets/create`.
2. **Test Validation Errors**:
   - Leave Subject blank and click **Submit Ticket**.
   - **Verify**: Form prevents submission with error message `Please enter a subject.`
   - Enter subject with 2 characters $\rightarrow$ error: `Subject must be at least 3 characters.`
   - Leave description blank $\rightarrow$ error: `Please describe your issue or request.`
3. **Submit Valid Ticket**:
   - Subject: `Printer on 2nd Floor Jammed`
   - Description: `Paper jam in tray 2, flashing orange error light.`
   - Category: Select `Hardware`
   - Priority: Select `Medium`
   - Attach file: (Optional test file)
   - Click **Submit Ticket**.
4. **Verify Redirect**: Instantly redirects to `/tickets/{id}` displaying newly generated ticket number (e.g. `IT-2026-0017`).

### 4.4 Ticket Details & Privacy
1. On `/tickets/{id}`:
   - **Left Column**: Subject, Description, Attachments section, Comments section.
   - **Right Column**: Ticket Details metadata card.
   - **CRITICAL PRIVACY CHECK**:
     - **NO "IT Actions" panel is rendered**.
     - **NO "Internal Note" radio button is rendered**. Only a single public comment textarea with "Send Reply" button.
     - **NO Assignment dropdown or buttons**.

### 4.5 Unauthorized Access Attempts (Direct URL)
1. In browser address bar, navigate to: `http://localhost:5173/employees`.
   - **Expected**: Immediately redirects to `/dashboard`.
2. In browser address bar, navigate to: `http://localhost:5173/audit`.
   - **Expected**: Immediately redirects to `/dashboard`.
3. In browser address bar, open a ticket belonging to another user (e.g., `/tickets/1` if created by someone else):
   - **Expected**: Page shows `Ticket not found` or `You do not have access to this ticket` with red alert banner and "Back to Tickets" button. DevTools Network tab returns `403 Forbidden` or `404 Not Found`.

---

## 5. ROLE TESTING: IT SUPPORT

### 5.1 Login & Identity
1. Log in as `support@arcofintech.com` / `Support@123!`.
2. **Verify Header**: Shows `Lisa Anderson` with `IT Support` badge and avatar initials `LA`.
3. **Verify Sidebar**:
   - Contains: `Dashboard`, `Tickets` (All tickets queue), `Employees`.
   - **MUST NOT CONTAIN**: `Audit Logs`, `Assets`, `Software`, etc.

### 5.2 Dashboard Verification
1. Click `Dashboard` (`/dashboard`).
2. Verify 4 operational metric cards:
   - **Assigned to Me**: Count of active tickets assigned to Lisa Anderson.
   - **In Progress**: Count of assigned tickets with status `in_progress`.
   - **Overdue Tickets**: Count of assigned tickets past SLA `due_date`.
   - **Resolved This Month**: Tickets resolved/closed by Lisa in current calendar month.
3. Verify **"My Active Work"** table:
   - Lists active tickets assigned to Lisa with SLA Due date, priority pill, and status.

### 5.3 Ticket Queue & Detail Operations
1. Click `Tickets` (`/tickets`).
2. Verify filter tabs: `All`, `Open`, `Assigned to Me`, `Unassigned`, `Resolved/Closed`.
3. Click on any ticket to open `/tickets/{id}`.
4. **Verify Right Column "IT Actions" Panel**:
   - **Assigned Technician Display**: Shows `Assigned Technician: [Name]` as a read-only block.
   - **CRITICAL RESTRICTION CHECK**:
     - **NO technician assignment dropdown is rendered for IT Support**.
     - **NO "Assign", "Reassign", or "Unassign" buttons are rendered**.
     - Assignment is restricted to IT Admin / Super Admin.
   - **Status Dropdown**: Rendered with statuses (`In Progress`, `Waiting for User`, `Waiting for Vendor`, etc.) + `Apply` button.
   - **Resolve Ticket Button**: Rendered (`Mark as Resolved`).
5. **Add Internal Note**:
   - In comments box, select the `Internal Note` radio button (yellow banner appears: *Internal note — only IT Staff can see this*).
   - Type: `Replaced paper roller. Testing print feed.`
   - Click `Add Internal Note`.
   - **Verify**: Appears with yellow border and `Internal Note` badge.
6. **Add Public Comment**:
   - Select `Public Reply` radio button.
   - Type: `We have replaced the roller. Please verify from your side.`
   - Click `Send Reply`.
   - **Verify**: Appears with clean blue styling.
7. **Change Status**:
   - Select `In Progress` from status dropdown $\rightarrow$ click `Apply`.
   - **Verify**: Status pill updates to `In Progress` immediately.
8. **Resolve Ticket**:
   - Click `Mark as Resolved`.
   - Enter resolution summary: `Replaced paper roller and cleared paper sensor.`
   - Click `Confirm Resolve`.
   - **Verify**: Status changes to `Resolved`, `Resolution Summary` card displays the explanation.

### 5.4 Employee Directory (Read-Only)
1. Click `Employees` in sidebar (`/employees`).
2. **Verify**:
   - List of employees loads.
   - **"+ Add Employee" button MUST NOT be visible**.
   - Click `View` on any employee to open `/employees/{id}`.
   - **"Edit Employee" and "Delete Employee" buttons MUST NOT be visible**.
3. Attempt direct PATCH API call via DevTools console or Postman:
   - `fetch('/api/v1/employees/1/', {method: 'PATCH', headers: {'Authorization': 'Bearer ...'}, body: JSON.stringify({job_title: 'Hacked'})})`
   - **Expected**: Backend returns `HTTP 403 Forbidden`.

### 5.5 Unauthorized Access (Audit Logs)
1. Navigate directly in address bar to: `http://localhost:5173/audit`.
   - **Expected**: Immediately redirects to `/dashboard`.
2. Inspect network tab: `GET /api/v1/audit-logs/` returns `HTTP 403 Forbidden`.

---

## 6. ROLE TESTING: IT ADMIN

### 6.1 Login & Identity
1. Log in as `itadmin@arcofintech.com` / `Admin@123!`.
2. **Verify Header**: Shows `David Kumar` with `IT Admin` badge and avatar initials `DK`.
3. **Verify Sidebar**:
   - Contains: `Dashboard`, `Tickets`, `Employees`, `Audit Logs`.

### 6.2 Operational Dashboard Verification & Metric Formula Validation
The IT Admin dashboard displays 5 live KPI cards. Verify each against the real database ticket records:

| Dashboard KPI | Meaning / Query Rule | How to Manually Verify |
| :--- | :--- | :--- |
| **Open Tickets** | Status is `new`, `open`, `in_progress`, `waiting_for_user`, or `waiting_for_vendor` | Go to `/tickets`, select filter `Open`. Count total items. |
| **Unassigned** | Active status AND `assigned_to` is empty | Go to `/tickets`, select filter `Unassigned`. Count total items. |
| **Overdue** | Active status AND `due_date < Current Time` | Check tickets where SLA Due is in the past with red `Overdue` badge. |
| **Critical** | Active status AND `priority = 'critical'` | Filter tickets by Priority `Critical`. Count items. |
| **Resolved Month** | Status is `resolved` or `closed` with resolution date in this month | Filter tickets by `Resolved/Closed`. Check dates. |

### 6.3 Unassigned Ticket Panel & Quick Dispatch
1. On `/dashboard`, locate the **"Unassigned Tickets"** panel.
2. Verify top unassigned tickets are listed with Ticket #, Subject, Category, Requester, Priority.
3. Click the **[Assign]** button next to any unassigned ticket.
4. **Verify Modal**:
   - Modal title: `Assign Ticket <IT-YYYY-XXXX>`.
   - Shows Subject.
   - Dropdown lists all eligible IT technicians (Lisa Anderson, David Kumar, Super Admin) with their current workload count (`X open`).
5. Select `Lisa Anderson (IT SUPPORT) — X open`.
6. Click **Confirm Assignment**.
7. **Verify Immediate Cascade**:
   - Success toast appears: `Assigned ticket IT-YYYY-XXXX to Lisa Anderson.`
   - Ticket disappears from "Unassigned Tickets" panel.
   - "Unassigned" KPI count decreases by 1.
   - In "Technician Workload" table, Lisa Anderson's `Open` count increases by 1.
   - In "Recent System Activity" feed, an entry appears: `David Kumar performed Ticket Assigned on Ticket IT-YYYY-XXXX (Unassigned → Lisa Anderson)`.

### 6.4 Overdue / Attention Panel
1. Locate the **"Requires Attention (Overdue)"** panel on `/dashboard`.
2. Verify tickets past due are listed with human-readable overdue calculation (e.g. `2d 4h overdue`).
3. Clicking on any overdue row navigates directly to `/tickets/{id}`.

### 6.5 Technician Workload Table
1. Review the **"Technician Workload"** table on `/dashboard`.
2. Verify all active IT staff are listed:
   - `Lisa Anderson` (`it_support`)
   - `David Kumar` (`it_admin`)
   - `Super Admin` (`super_admin`)
3. Verify 3 numeric columns for each tech: `Open`, `In Progress`, `Overdue`.
4. Check that regular employees (e.g. Kevin Wilson) are **NOT** listed in this table.

### 6.6 Full Assignment Controls on Ticket Detail Page
1. Navigate to `/tickets/{id}` for an unassigned ticket.
2. In the right column "IT Actions" panel:
   - Verify technician dropdown is populated.
   - Select a technician and click **Assign Ticket** $\rightarrow$ status changes from `New` to `Open` automatically if ticket was `New`.
   - Verify button changes to **Reassign** and red **Unassign** button appears.
   - Click **Unassign** $\rightarrow$ ticket becomes unassigned, status reflects unassigned state.

### 6.7 Employee Directory Management (Add & Edit)
1. Navigate to `/employees`.
2. **Verify "+ Add Employee" button is visible** at the top right.
3. Click **"+ Add Employee"**:
   - Fill in:
     - Employee ID: `EMP099`
     - Full Name: `Test Operational User`
     - Email: `testops@arcofintech.com`
     - Department: Select `IT`
     - Job Title: `DevOps Engineer`
     - Location: `Dubai, UAE`
     - Status: `Active`
   - Click **Save Employee**.
   - **Verify**: Modal closes, success banner displays, new employee is created and recorded in Audit Log.
4. Open the created employee `/employees/{id}`:
   - Click **Edit Employee**.
   - Change Job Title to: `Senior DevOps Engineer`.
   - Click **Update Employee**.
   - **Verify**: Changes persist, audit log records `Employee Updated`.

---

## 7. ROLE TESTING: SUPER ADMIN

### 7.1 Login & Identity
1. Log in as `admin@arcofintech.com` / `Admin@123!`.
2. **Verify Header**: Shows `Admin User` (or full name) with `Super Admin` badge.
3. **Verify Sidebar**: Full admin navigation (`Dashboard`, `Tickets`, `Employees`, `Audit Logs`).

### 7.2 Capabilities Verification
1. Super Admin possesses all IT Admin capabilities:
   - Full ticket lifecycle (Create, Assign, Reassign, Unassign, Change Status, Resolve, Close).
   - Full employee lifecycle (Create, Edit, Delete).
   - Full access to Audit Logs (`/audit`).
   - Receives notifications when assigned to tickets.

### 7.3 Feature Boundaries
| Hypothetical Feature | Current Application Status |
| :--- | :--- |
| **System Settings / Tenant Config** | **NOT IMPLEMENTED — DO NOT TEST** |
| **Role Management / RBAC Editor UI** | **NOT IMPLEMENTED — DO NOT TEST** |
| **Asset Tracking** | **NOT IMPLEMENTED — DO NOT TEST** |
| **Password Reset UI for Other Users** | **NOT IMPLEMENTED — DO NOT TEST** |

---

## 8. END-TO-END REAL-WORLD TICKET LIFECYCLE TEST

Execute this test across 3 concurrent browser sessions:
- **Session 1 (Chrome Regular):** Logged in as `employee@arcofintech.com`
- **Session 2 (Chrome Incognito):** Logged in as `itadmin@arcofintech.com`
- **Session 3 (Microsoft Edge):** Logged in as `support@arcofintech.com`

---

### Step 1: Employee Creates Ticket
- **Actor:** Employee (Chrome Regular)
- **Action:**
  1. Navigate to `/tickets/create`.
  2. Subject: `VPN Connectivity Failure from Remote Office`
  3. Description: `Cannot authenticate to the corporate gateway after password change. Error code 403.`
  4. Category: `Network / Connectivity`
  5. Priority: `High` (SLA: 12 Hours)
  6. Click `Submit Ticket`.
- **Expected Result:**
  - Ticket created (e.g. `IT-2026-0018`).
  - Status is `New`.
  - Assigned To is `Unassigned`.
  - SLA Due date is set to Current Time + 12 Hours.
- **Verification:**
  - Employee's `/tickets` list displays the ticket.
  - In MySQL Workbench: `SELECT * FROM tickets_ticket WHERE ticket_number = 'IT-2026-0018';` shows `status = 'new'`, `assigned_to_id IS NULL`.

---

### Step 2: IT Admin Dispatches Ticket
- **Actor:** IT Admin (Chrome Incognito)
- **Action:**
  1. Open `/dashboard`.
  2. Notice `Unassigned Tickets` count incremented by 1.
  3. In `Unassigned Tickets` panel, locate `IT-2026-0018`.
  4. Click `Assign`.
  5. Select `Lisa Anderson (IT SUPPORT)`.
  6. Click `Confirm Assignment`.
- **Expected Result:**
  - Ticket assigned to Lisa Anderson.
  - Ticket status transitions from `New` to `Open`.
  - Lisa's Open ticket count in Technician Workload table increments by 1.
- **Verification:**
  - Audit log recorded: `David Kumar performed Ticket Assigned on Ticket IT-2026-0018 (Unassigned → Lisa Anderson)`.
  - In MySQL Workbench: `SELECT status, assigned_to_id FROM tickets_ticket WHERE ticket_number = 'IT-2026-0018';` shows status `open`.

---

### Step 3: IT Support Receives Notification & Begins Work
- **Actor:** IT Support (Edge)
- **Action:**
  1. Observe the **Header Notification Bell**:
     - Red badge displays count `1` (or increments by 1).
  2. Click the bell icon:
     - Popover opens showing: `Ticket Assigned: IT-2026-0018 — You have been assigned to ticket IT-2026-0018...`
  3. Click the notification item:
     - Automatically navigates to `/tickets/{id}`.
     - Unread count badge decreases by 1.
  4. In right column IT Actions:
     - Select status `In Progress` $\rightarrow$ click `Apply`.
- **Expected Result:**
  - Status changes to `In Progress`.
  - In Lisa's dashboard, `In Progress` count increments.
- **Verification:**
  - Employee receives notification: `Ticket IT-2026-0018 Status Updated: Ticket status changed from open to in progress.`

---

### Step 4: IT Support Adds Internal Note & Public Reply
- **Actor:** IT Support (Edge)
- **Action:**
  1. In Comments section on `/tickets/{id}`, select `Internal Note`.
  2. Enter: `Checked RADIUS server logs. Found expired token binding.`
  3. Click `Add Internal Note`.
  4. Switch to `Public Reply`.
  5. Enter: `We have reset your gateway certificate profile. Please disconnect and reconnect your VPN client.`
  6. Click `Send Reply`.
- **Expected Result:**
  - Both comments appear in the ticket thread for IT Support.
  - Internal note has distinct yellow background and warning indicator.
  - Public reply has clean blue/white background.
- **Privacy Verification:**
  - Switch to **Employee (Chrome Regular)** and refresh the ticket page.
  - **VERIFY:** The public reply is visible.
  - **CRITICAL:** The internal note (`Checked RADIUS server logs...`) is **COMPLETELY ABSENT** from the DOM and network response.

---

### Step 5: Employee Tests & Responds
- **Actor:** Employee (Chrome Regular)
- **Action:**
  1. Observe notification bell: `New reply on IT-2026-0018`.
  2. In ticket comments box, enter: `Confirmed! VPN connects smoothly now. Thank you.`
  3. Click `Send Reply`.
- **Expected Result:**
  - Comment posted.
  - IT Support receives notification: `New reply on IT-2026-0018 — Kevin Wilson replied on ticket IT-2026-0018.`

---

### Step 6: IT Support Resolves Ticket
- **Actor:** IT Support (Edge)
- **Action:**
  1. In right column IT Actions, click `Mark as Resolved`.
  2. Enter Resolution Summary: `Reset RADIUS certificate binding and re-synchronized user directory account.`
  3. Click `Confirm Resolve`.
- **Expected Result:**
  - Status updates to `Resolved`.
  - Green `Resolution Summary` card displays on left column.
  - Employee receives in-app notification: `Ticket IT-2026-0018 Resolved`.
  - In MySQL Workbench: `SELECT status, resolution_summary, resolved_at FROM tickets_ticket WHERE ticket_number = 'IT-2026-0018';` shows populated data.

---

### Step 7: IT Admin Closes Ticket
- **Actor:** IT Admin (Chrome Incognito)
- **Action:**
  1. Navigate to `/tickets/{id}`.
  2. Under IT Actions, locate `Close Ticket` button.
  3. Click `Close Ticket`.
- **Expected Result:**
  - Status pill changes to `Closed`.
  - Ticket is finalized.
- **Verification:**
  - Audit log shows: `David Kumar performed Ticket Closed on Ticket IT-2026-0018`.

---

## 9. IN-APP NOTIFICATIONS TESTING

### 9.1 Notification Event Matrix

| Event Trigger | Performed By | Recipient | Expected Notification Title | Expected Message Snippet |
| :--- | :--- | :--- | :--- | :--- |
| **Ticket Assigned** | IT Admin | Assigned Tech | `Ticket Assigned: <Number>` | `You have been assigned to ticket...` |
| **Ticket Reassigned**| IT Admin | New Tech | `Ticket Assigned: <Number>` | `You have been assigned to ticket...` |
| **Status Changed** | IT Staff | Ticket Requester | `Ticket <Number> Status Updated`| `Ticket status changed from X to Y.` |
| **IT Public Reply** | IT Staff | Ticket Requester | `New reply on <Number>` | `IT Support replied on ticket...` |
| **User Public Reply**| Requester | Assigned Tech | `New reply on <Number>` | `<User Name> replied on ticket...` |
| **Ticket Resolved** | IT Staff | Ticket Requester | `Ticket <Number> Resolved` | `Your ticket <Number> has been marked as Resolved...` |
| **Internal Note** | IT Staff | *Nobody* | **NO NOTIFICATION GENERATED** (Strict privacy) | — |

### 9.2 Notification Bell UI Checklist
- [ ] Bell icon displays in header next to user profile.
- [ ] Counter badge appears when unread count > 0.
- [ ] Badge displays `99+` if unread count exceeds 99.
- [ ] Clicking bell opens popover dropdown.
- [ ] Unread items have blue dot indicator and light blue background.
- [ ] Read items have neutral white background.
- [ ] Timestamps display relative time (`just now`, `5m ago`, `2h ago`, `3d ago`).
- [ ] Clicking any notification item marks it as read and redirects to ticket.
- [ ] "Mark all read" button marks entire list as read, sets badge count to 0.
- [ ] Clicking outside popover closes the dropdown cleanly.

---

## 10. SYSTEM AUDIT LOGS TESTING

### 10.1 Access Control
- **IT Admin / Super Admin**: Route `/audit` accessible; sidebar link visible; API returns `HTTP 200 OK`.
- **IT Support**: Route `/audit` redirects to `/dashboard`; sidebar link hidden; API returns `HTTP 403 Forbidden`.
- **Employee**: Route `/audit` redirects to `/dashboard`; sidebar link hidden; API returns `HTTP 403 Forbidden`.

### 10.2 Audit Events Verification Table
Perform each action below and verify the corresponding record appears at `http://localhost:5173/audit`:

| Action Triggered | Target Type | Expected Action Badge | What Description Should Contain |
| :--- | :--- | :--- | :--- |
| Create new employee | `Employee` | `Employee Created` | `Created employee <Name> (<Title>) in <Dept>` |
| Update employee details | `Employee` | `Employee Updated` | `Updated employee details for <Name>` |
| Create ticket | `Ticket` | `Ticket Created` | `Created ticket "<Subject>" with <Priority> priority` |
| Assign ticket | `Ticket` | `Ticket Assigned` | `Unassigned → <Technician Name>` |
| Reassign ticket | `Ticket` | `Ticket Reassigned` | `<Old Tech> → <New Tech>` |
| Unassign ticket | `Ticket` | `Ticket Unassigned` | `<Old Tech> → Unassigned` |
| Change status | `Ticket` | `Ticket Status Changed` | `Status changed from <Old> to <New>` |
| Resolve ticket | `Ticket` | `Ticket Resolved` | `Resolution: <Summary Snippet>` |
| Close ticket | `Ticket` | `Ticket Closed` | `Ticket closed` |

### 10.3 Search & Filter Controls
1. On `/audit`:
   - Enter technician name or ticket number into search box $\rightarrow$ click `Search`.
   - Select action filter `Ticket Assigned` $\rightarrow$ table displays only assignment events.
   - Click `Clear Filters` $\rightarrow$ all audit records restored.
   - Verify pagination: `Showing 1–15 of X events · Page 1 of Y`.

---

## 11. EMPLOYEE DIRECTORY & PAGINATION DEEP DIVE

This section specifically verifies the resolution of the Phase 2 pagination bug (where Page 2 returned HTTP 404).

### 11.1 Step-by-Step Pagination Verification
1. Log in as `itadmin@arcofintech.com`.
2. Navigate to `http://localhost:5173/employees`.
3. **Inspect Page 1**:
   - Table displays exactly **10 employees** (EMP001 to EMP010).
   - Bottom footer displays: `Showing 1–10 of 15 (or 16) employees · Page 1 of 2`.
   - **Prev** button is `disabled`.
   - **Next** button is `enabled`.
4. Open Chrome DevTools (`F12` $\rightarrow$ **Network** tab, filter by `Fetch/XHR`).
5. Click **Next** (or Page 2):
   - **Observe Network Request**: `GET /api/v1/employees/?page=2&page_size=10`.
   - **VERIFY HTTP STATUS**: Must be **`200 OK`** (NOT `404 Not Found`).
   - **VERIFY PAYLOAD**: `results` contains 5 (or 6) remaining employees (EMP011 to EMP015/016).
   - **Inspect Table**: Displays remaining employees cleanly.
   - **Inspect Bottom Footer**: `Showing 11–15 of 15 employees · Page 2 of 2`.
   - **Next** button is now `disabled`.
   - **Prev** button is now `enabled`.
6. Click **Prev**:
   - Returns to Page 1 with HTTP 200 OK.
7. **Test Browser Refresh on Page 2**:
   - While on Page 2, press `F5` (browser refresh).
   - **Expected**: Page reloads cleanly without white screen or crash.

### 11.2 Search & Filter Pagination Reset
1. On `/employees`, type `Sarah` into search box.
2. Verify table filters to Sarah Chen (`EMP002`).
3. Verify footer updates to: `Showing 1–1 of 1 employees · Page 1 of 1`. Both Prev and Next are disabled.
4. Clear search box $\rightarrow$ list resets to full 10 items on Page 1.

---

## 12. SECURITY & DIRECT URL PERMISSION TESTING

Open Chrome DevTools Console and Network tabs while testing direct URLs:

| Scenario | Tested URL | Expected Frontend Result | Expected API HTTP Status |
| :--- | :--- | :--- | :--- |
| **Unauthenticated user** | `/dashboard` | Redirects to `/login` | `401 Unauthorized` |
| **Unauthenticated user** | `/tickets` | Redirects to `/login` | `401 Unauthorized` |
| **Employee** | `/employees` | Redirects to `/dashboard` | `403 Forbidden` (if API called) |
| **Employee** | `/employees/1` | Redirects to `/dashboard` | `403 Forbidden` |
| **Employee** | `/audit` | Redirects to `/dashboard` | `403 Forbidden` |
| **Employee** | Another user's ticket `/tickets/3` | Displays "Ticket not found" alert | `403 Forbidden` on API |
| **IT Support** | `/audit` | Redirects to `/dashboard` | `403 Forbidden` |
| **IT Support** | Add Employee POST `/api/v1/employees/` | Button hidden; API blocked | `403 Forbidden` |
| **IT Support** | Close Ticket POST `/api/v1/tickets/1/close/`| Button disabled/API blocked | `403 Forbidden` |

---

## 13. FILE ATTACHMENTS TESTING

### 13.1 Upload Testing
1. Log in as `employee@arcofintech.com`.
2. Open any active ticket `/tickets/{id}`.
3. Locate **Attachments** card.
4. Click `Choose File`:
   - Select a valid file (e.g. `.png`, `.jpg`, `.pdf`, `.txt`, `.docx` under 10MB).
   - **Verify**: Upload spinner appears, file uploads, attachment list shows file name, size (e.g. `142.5 KB`), and uploader name.
5. **Test Invalid File Types**:
   - Try uploading an `.exe`, `.bat`, or `.sh` file.
   - **Expected**: Backend serializer rejects with error: `Unsupported file extension.`
6. **Test File Size Limit**:
   - Try uploading a file > 10MB.
   - **Expected**: Backend rejects with error: `File size exceeds 10MB limit.`

### 13.2 Secure Authenticated Download Testing
1. Click the **Download** button next to an attachment.
2. **Observe Network Tab**:
   - Request goes to: `GET /api/v1/tickets/{ticket_id}/attachments/{att_id}/download/`.
   - Sends `Authorization: Bearer <token>`.
   - Returns `Content-Disposition: attachment; filename="..."` with `200 OK`.
   - Browser initiates file save prompt.
3. **Cross-User Attachment Privacy Test**:
   - Copy the download URL: `http://localhost:8000/api/v1/tickets/1/attachments/1/download/`.
   - Log out and log in as another employee who does not own Ticket 1.
   - Attempt to fetch the URL.
   - **Expected**: Returns `HTTP 403 Forbidden` with log message: `Unauthorized attachment download attempt`.

---

## 14. ERROR HANDLING & EDGE CASES

| Failure Scenario | How to Trigger | Expected UI Behavior | Expected System Behavior |
| :--- | :--- | :--- | :--- |
| **Backend Offline** | Stop Django server (`Ctrl+C` in Terminal 1) | Red alert banner: *"Unable to load... Please check connection"* | No white screen, retry button available |
| **Invalid Login Credentials** | Enter `employee@arcofintech.com` / `WrongPassword` | Red error: *"Invalid email or password"* | No crash, form remains editable |
| **Non-Existent Ticket ID** | Navigate to `/tickets/999999` | "Ticket not found" screen with "Back to Tickets" button | `HTTP 404 Not Found` |
| **Non-Existent Employee ID**| Navigate to `/employees/999999` | Error banner with retry / back options | `HTTP 404 Not Found` |
| **Expired JWT Token** | Clear `arco_access_token` from localStorage | Interceptor triggers refresh or redirects to `/login` | Graceful redirect |

---

## 15. BROWSER DEVTOOLS INSPECTION GUIDE

Press `F12` in Chrome/Edge. Keep DevTools open on the right side of the screen during testing.

### A. Console Tab
- **Expected Normal Logs**:
  - `[Auth] Token found, initializing user session`
  - `[Dashboard] Fetching dashboard metrics`
- **What Must NEVER Appear**:
  - `Uncaught TypeError: Cannot read properties of undefined`
  - `Warning: Cannot update a component while rendering a different component`
  - Passwords or raw JWT tokens logged in plain text.

### B. Network Tab (Filter: `Fetch/XHR`)
- Inspect each API response:
  - `POST /api/v1/auth/login/` $\rightarrow$ `200 OK` (payload includes `access`, `refresh`, `user`)
  - `GET /api/v1/dashboard/stats/` $\rightarrow$ `200 OK`
  - `GET /api/v1/employees/?page=1&page_size=10` $\rightarrow$ `200 OK`
  - `GET /api/v1/employees/?page=2&page_size=10` $\rightarrow$ `200 OK`
  - `GET /api/v1/audit-logs/` $\rightarrow$ `200 OK` (Admin) / `403 Forbidden` (Support/Employee)
  - `GET /api/v1/notifications/` $\rightarrow$ `200 OK`

---

## 16. BACKEND CONSOLE & FILE LOGGING GUIDE

Monitor PowerShell Terminal 1 where Django `runserver` is executing.

### Normal Log Output Examples
```text
[2026-09-02 12:30:00] INFO [apps.accounts:45] Login successful: employee@arcofintech.com (Role: employee)
[2026-09-02 12:30:15] INFO [apps.tickets:89] Ticket created: IT-2026-0018 (Priority: high, Requester: employee@arcofintech.com)
[2026-09-02 12:30:30] INFO [apps.core:24] Audit: [Ticket Created] Created ticket "VPN Failure" with high priority by Kevin Wilson on Ticket IT-2026-0018
[2026-09-02 12:30:45] INFO [apps.tickets:186] Ticket IT-2026-0018 assigned: Unassigned → support@arcofintech.com by itadmin@arcofintech.com
[2026-09-02 12:30:45] INFO [apps.core:41] Notification created for support@arcofintech.com: Ticket Assigned: IT-2026-0018
```

### Log File Location
Log entries are continuously appended to:
`C:\Users\SyedSalman\.gemini\antigravity\scratch\arco-it-hub\backend\logs\arco_it_hub.log`

---

## 17. DATABASE VERIFICATION (MYSQL WORKBENCH QUERIES)

Open MySQL Workbench and run these queries to verify database state after UI actions:

```sql
USE arco_it_hub;

-- 1. Verify Recent Tickets
SELECT id, ticket_number, subject, priority, status, requester_id, assigned_to_id, created_at, due_date
FROM tickets_ticket
ORDER BY id DESC LIMIT 5;

-- 2. Verify Ticket History
SELECT id, ticket_id, actor_id, action, field_name, old_value, new_value, created_at
FROM tickets_tickethistory
ORDER BY id DESC LIMIT 10;

-- 3. Verify System Audit Logs
SELECT id, timestamp, actor_name, action, target_type, target_id, description
FROM core_auditlog
ORDER BY id DESC LIMIT 10;

-- 4. Verify In-App Notifications
SELECT id, recipient_id, title, message, is_read, created_at
FROM core_notification
ORDER BY id DESC LIMIT 10;

-- 5. Verify Employee Record
SELECT id, employee_id, full_name, email, job_title, department_id, status
FROM employees_employee
ORDER BY id DESC LIMIT 5;
```

---

## 18. UI/UX CHECKLIST

- [ ] **No Blank Screens**: Every page transition renders a valid view or loading spinner.
- [ ] **Header Alignment**: Title, Notification Bell, User Name, Role Badge, and Avatar are vertically aligned.
- [ ] **Sidebar Active State**: Active route is highlighted with blue background (`#3A7BE0`).
- [ ] **Form Validations**: Required fields highlight errors in red with clear helper messages.
- [ ] **Status Badges**: Colors match status (`New`: Blue, `In Progress`: Orange, `Resolved`: Green, `Closed`: Slate).
- [ ] **Priority Badges**: `Low`: Gray, `Medium`: Blue, `High`: Orange, `Critical`: Red with flame icon.
- [ ] **Modal Backdrop**: Add Employee and Assign Ticket modals blur background cleanly and close on `Cancel` or `X`.

---

## 19. BROWSER REFRESH & SESSION PERSISTENCE TESTING

For each URL below, navigate to the page, press `F5` (Refresh), and verify session remains intact:
1. `http://localhost:5173/dashboard` $\rightarrow$ Metric cards reload with real values.
2. `http://localhost:5173/tickets` $\rightarrow$ Queue reloads.
3. `http://localhost:5173/tickets/{id}` $\rightarrow$ Ticket details, comments, and actions remain visible.
4. `http://localhost:5173/employees` $\rightarrow$ Directory reloads on Page 1.
5. `http://localhost:5173/audit` $\rightarrow$ Audit table reloads.

---

## 20. MULTI-USER REAL-TIME WORKFLOW SETUP

To test multi-user interactions side-by-side without session conflicts:

```
┌───────────────────────────────┐  ┌───────────────────────────────┐  ┌───────────────────────────────┐
│     CHROME REGULAR WINDOW     │  │    CHROME INCOGNITO WINDOW    │  │        MICROSOFT EDGE         │
│     Role: EMPLOYEE            │  │    Role: IT ADMIN             │  │        Role: IT SUPPORT       │
│     employee@arcofintech.com  │  │    itadmin@arcofintech.com    │  │        support@arcofintech.com│
└───────────────────────────────┘  └───────────────────────────────┘  └───────────────────────────────┘
```
1. Position windows side-by-side.
2. Create ticket in Chrome Regular.
3. Watch ticket appear on Chrome Incognito dashboard unassigned panel.
4. Assign in Chrome Incognito $\rightarrow$ Observe bell badge light up in Microsoft Edge.

---

## 21. CROSS-MODULE DATA CONSISTENCY TESTS

When an action occurs, verify that data updates consistently across all 6 views:

```
                                  Action: Admin Assigns Ticket #IT-2026-0018 to Lisa
                                                         │
         ┌───────────────────┬───────────────────┼───────────────────┬───────────────────┐
         ▼                   ▼                   ▼                   ▼                   ▼
    Ticket Detail        Ticket List         Dashboard           Workload            Audit Log
   Assigned To:        Assigned Column:   Unassigned Count    Lisa's Open Count   Entry Recorded:
   Lisa Anderson        Lisa Anderson       Decreases by 1      Increases by 1     Ticket Assigned
```

---

## 22. MANUAL TEST EXECUTION TABLES

### Table 1: Authentication & Navigation Tests
| Test ID | Scenario | Steps | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **AUTH-01** | Valid Employee Login | Enter employee credentials | Dashboard loads, Kevin Wilson displayed | PASS / FAIL |
| **AUTH-02** | Valid IT Support Login | Enter support credentials | Dashboard loads, Lisa Anderson displayed | PASS / FAIL |
| **AUTH-03** | Valid IT Admin Login | Enter itadmin credentials | Dashboard loads, David Kumar displayed | PASS / FAIL |
| **AUTH-04** | Invalid Password | Enter valid email with wrong password | Error: "Invalid email or password" | PASS / FAIL |
| **AUTH-05** | Logout | Click Logout in sidebar bottom | Redirects to `/login`, storage cleared | PASS / FAIL |

### Table 2: Employee Workflow Tests
| Test ID | Scenario | Steps | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **EMP-01** | View My Dashboard | Open `/dashboard` | Shows My Open, In Progress, Resolved stats | PASS / FAIL |
| **EMP-02** | Create Ticket Validation | Submit empty form on `/tickets/create` | Errors: "Please enter a subject", etc. | PASS / FAIL |
| **EMP-03** | Create Valid Ticket | Fill subject, category, priority, description | Redirects to `/tickets/{id}`, status New | PASS / FAIL |
| **EMP-04** | Internal Notes Hidden | Inspect comments section as Employee | Internal note radio & notes invisible | PASS / FAIL |
| **EMP-05** | Add Public Comment | Type reply and click "Send Reply" | Comment appears in thread | PASS / FAIL |
| **EMP-06** | Blocked Directory URL | Navigate to `/employees` in address bar | Redirects to `/dashboard` | PASS / FAIL |
| **EMP-07** | Blocked Audit URL | Navigate to `/audit` in address bar | Redirects to `/dashboard` | PASS / FAIL |

### Table 3: IT Support Workflow Tests
| Test ID | Scenario | Steps | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **SUP-01** | Support Dashboard | Open `/dashboard` | Shows Assigned to Me, Overdue, In Progress | PASS / FAIL |
| **SUP-02** | Assignment Hidden | Open `/tickets/{id}` | No assign dropdown or assign buttons visible | PASS / FAIL |
| **SUP-03** | Add Internal Note | Select "Internal Note", submit note | Yellow highlighted note added | PASS / FAIL |
| **SUP-04** | Change Status | Select `In Progress` and click Apply | Status pill updates immediately | PASS / FAIL |
| **SUP-05** | Resolve Ticket | Click Mark as Resolved, enter summary | Ticket resolves, summary displayed | PASS / FAIL |
| **SUP-06** | Read-Only Employees | Open `/employees` | List visible, Add/Edit buttons absent | PASS / FAIL |

### Table 4: IT Admin Workflow Tests
| Test ID | Scenario | Steps | Expected Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| **ADM-01** | Admin Dashboard KPIs | Check 5 operational cards | Real DB numbers match ticket queues | PASS / FAIL |
| **ADM-02** | Quick Assign Modal | Click Assign on Unassigned Panel | Modal opens with tech workload counts | PASS / FAIL |
| **ADM-03** | Confirm Assignment | Select tech, confirm | Ticket assigned, audit log created | PASS / FAIL |
| **ADM-04** | Reassign / Unassign | Open `/tickets/{id}`, click Reassign/Unassign | Assignee updates, audit log records event | PASS / FAIL |
| **ADM-05** | Close Ticket | Open resolved ticket, click Close Ticket | Ticket status changes to Closed | PASS / FAIL |
| **ADM-06** | Employee Directory CRUD | Add new employee, edit employee | Employee saved, changes persist | PASS / FAIL |
| **ADM-07** | Employee Pagination | Click Page 2 on `/employees` | Page 2 loads with 200 OK (NO 404) | PASS / FAIL |
| **ADM-08** | Audit Log Viewing | Open `/audit`, filter by action | Filtered table of audit events displays | PASS / FAIL |

---

## 23. REUSABLE BUG REPORT TEMPLATE

```markdown
### BUG REPORT

- **BUG ID:** BUG-001
- **Severity:** [CRITICAL / HIGH / MEDIUM / LOW]
- **Role Under Test:** [Employee / IT Support / IT Admin / Super Admin]
- **Page / URL:** e.g. http://localhost:5173/employees
- **Test Case ID:** e.g. ADM-07

#### Steps to Reproduce:
1. Log in as ...
2. Navigate to ...
3. Click on ...
4. Enter ...

#### Expected Result:
What the application should have done.

#### Actual Result:
What the application actually did (e.g. error banner, white screen, 404).

#### Technical Details:
- **Browser:** [Chrome / Edge / Firefox]
- **Console Error:** (Copy from F12 Console)
- **Network Request & HTTP Status:** (e.g. GET /api/v1/employees/?page=2 -> 404 Not Found)
- **Django Terminal Output:** (Copy relevant traceback from PowerShell)
- **Screenshot:** (Attach or describe)
```

---

## 24. MASTER VERIFICATION MATRIX

| Functional Area | Employee | IT Support | IT Admin | Super Admin | Manual Test Status |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Authentication & Logout** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Dashboard Metrics** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Ticket Creation** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Ticket Detail View** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Ticket Assignment** | N/A | N/A | PASS | PASS | [ ] Tested |
| **Status Workflow** | N/A | PASS | PASS | PASS | [ ] Tested |
| **Resolution** | N/A | PASS | PASS | PASS | [ ] Tested |
| **Closing** | N/A | N/A | PASS | PASS | [ ] Tested |
| **Public Comments** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Internal Notes (Privacy)** | PASS (Hidden) | PASS | PASS | PASS | [ ] Tested |
| **Attachments (Upload/Download)** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Notifications Bell** | PASS | PASS | PASS | PASS | [ ] Tested |
| **Employee Directory View** | N/A (Blocked) | PASS | PASS | PASS | [ ] Tested |
| **Employee Directory Page 2** | N/A | PASS | PASS | PASS | [ ] Tested |
| **Employee Add / Edit** | N/A | N/A (Blocked) | PASS | PASS | [ ] Tested |
| **Audit Logs Page** | N/A (Blocked) | N/A (Blocked) | PASS | PASS | [ ] Tested |

---

## 25. FINAL GO / NO-GO CHECKLIST

Before approving commencement of the next major development phase, verify all items below:

- [ ] All 4 demo accounts log in and log out smoothly.
- [ ] Employee cannot view other employees' tickets or directory.
- [ ] Employee cannot see internal notes in UI or network responses.
- [ ] IT Support can update status, add notes, and resolve tickets.
- [ ] IT Support cannot assign or reassign tickets (admin only).
- [ ] IT Admin can assign tickets from both Dashboard panel and Ticket Details.
- [ ] IT Admin dashboard KPI numbers match real database ticket counts.
- [ ] Technician Workload table reflects real ticket counts per technician.
- [ ] Employee Directory pagination Page 1 $\rightarrow$ Page 2 works with HTTP 200 (No 404).
- [ ] Notification bell updates unread count and navigates to tickets.
- [ ] Audit logs accurately record employee edits, ticket assignment, status changes, and resolution.
- [ ] Attachments can be uploaded and downloaded securely.
- [ ] Direct navigation to unauthorized URLs redirects safely without white screen.
- [ ] Chrome DevTools console has no unhandled JavaScript exceptions.
- [ ] Django terminal reports no unhandled 500 server errors.
- [ ] MySQL database contains consistent data across all tables.

---
**READY FOR NEXT DEVELOPMENT PHASE:** `[ YES / NO ]`  
*(Sign off here after completing all manual tests)*
