---
title: "NexaBI User Manual"
subtitle: "Turn Data Into Decisions."
author: "Version 0.9.0"
---

# 1. What NexaBI is

NexaBI turns Excel workbooks into dashboards. You upload a workbook, NexaBI reads its worksheets and columns, you define the numbers you care about (KPIs and calculations), and you build dashboards with KPI cards, charts and tables. Dashboards can be shared, exported to PDF, PowerPoint, Excel, PNG or CSV, and published with a link.

Three rules shape everything in the product:

- **Your numbers come only from your data.** Every figure is calculated from your workbook. NexaBI never shows sample or invented values, and it never changes your original Excel file.
- **You choose the fields.** NexaBI does not guess which column is "revenue". You pick columns yourself (templates ask you to match columns to slots).
- **Nothing is shared by accident.** Dashboards are private until you share them.

The AI features are optional. Everything in this manual works without any AI key.

# 2. Installing and starting

## 2.1 Portable bundle (Windows or Linux)

1. Install Python 3.11 or newer from python.org. On Windows tick **Add python.exe to PATH**.
2. Unzip the NexaBI folder anywhere, for example `C:\NexaBI`.
3. Double-click **Start-NexaBI.bat** (Linux/macOS: `python3 nexabi_launcher.py`).
4. Wait for the window to say "NexaBI is running". Your browser opens automatically.
5. Keep that black window open while you work. Close it to stop NexaBI.

The first start needs internet once, to install components into a private folder. Open NexaBI only through the launcher: the link it opens contains a one-time secret.

**Where your data lives:** Windows `%LOCALAPPDATA%\NexaBI\data`; Linux `~/.local/share/NexaBI/data`. Update by unzipping a newer bundle and starting it; your data stays. Back up by copying the data folder while NexaBI is closed.

## 2.2 Windows installer (.exe)

The installer must be built on a Windows PC with Rust, Node and Python. Run `Build-Installer.ps1` from the source folder (details in `docs/DESKTOP.md`). The installer has not been built or tested by the NexaBI authors in their build environment; if you build it, test it on your machine before rolling it out.

## 2.3 Running from source (developers)

Backend: `cd backend`, create a virtual environment, `pip install -r requirements.txt`, then `uvicorn app.main:create_app --factory --port 8000`. Frontend: `cd apps/web`, `npm ci`, `npm run dev`.

# 3. First sign-in

On the first screen choose **Create one** and register. **The first account becomes the administrator.** Later accounts are created according to your server's registration setting (open, closed, or by an administrator). Sign in with your e-mail and password. If you turned on two-factor sign-in you will also be asked for a code.

# 4. Finding your way around

The left menu has: **Home**, **My Projects**, **Data Sources**, **My Dashboards**, **Templates**, **AI Builder**, **Exports**, and **Settings**. Your account menu is at the bottom left. The **Collapse** button shrinks the menu.

**Keyboard shortcuts.** Press `g` then a letter: `h` Home, `p` Projects, `d` Dashboards, `s` Data Sources, `e` Exports, `a` Account. Press `?` to see the list. Shortcuts do not fire while you are typing.

# 5. Projects

A project groups related files and dashboards (for example "Sales 2026"). Open **My Projects** and choose **New project**, give it a name and an optional description. From a project page you can edit or delete it, see its data sources and its dashboards.

If you belong to an organization you can place a project inside it when you create or edit it, which lets organization members work on it according to their role. Moving a project into or out of an organization is done from the project's edit dialog.

# 6. Bringing in data

## 6.1 Upload

Open a project, go to its **Data Sources** tab and upload an Excel workbook (drag it in, or choose **Browse files**). The original file is stored untouched.

## 6.2 Process and explore

Choose **Process** on the file. NexaBI reads each worksheet, detects the header row, and infers a type for each column (text, integer, decimal, currency, percentage, date, date and time, boolean). Open the worksheet to see:

- **Preview** of the rows, with search and paging.
- **Columns** with their names and inferred types.
- **Profile**: counts of filled and empty cells, distinct values, minimum, maximum and average.
- **Header**: if NexaBI picked the wrong header row, set the right one manually and reprocess.

Large worksheets are analysed up to a row limit; if a sheet is longer NexaBI tells you that it was truncated rather than hiding it.

# 7. Calculations and KPIs

Open a worksheet and go to its calculation workspace.

- **KPIs** are single numbers: a total, average, count, distinct count, minimum, maximum or median of a column, or a ratio of two such values (for example cost as a percentage of revenue). Choose a format: number, currency or percentage.
- **Measures** are reusable calculated values built from your columns.
- Every result carries its **trace**: the formula, the source fields, filters applied and when it was calculated. A ratio with a zero denominator returns an empty result with an explanation, never a fake zero.

KPI names must be unique within a worksheet.

# 8. Building a dashboard

There are three ways to create a dashboard.

## 8.1 From a template (fastest)

See chapter 9.

## 8.2 With the wizard

Choose **My Dashboards → New dashboard** (or **New dashboard** inside a project). The wizard walks you through choosing the project and worksheet, the KPIs to show, the dimensions (categories and dates) and measures, then proposes charts using fixed rules (for example a line chart for a measure over time, a bar chart for a measure by category). You approve or change the charts before the dashboard is created. It is always created as a **draft**.

## 8.3 With the builder (full control)

Open a dashboard and choose **Edit**. In the builder you can add pages, add KPI cards, charts and tables, move and resize them, set titles, choose the visualization (KPI, bar, horizontal bar, line, area, pie, donut, scatter, table), set sorting and limits, and add filters. Changes are saved as you go, with undo and redo. Use **Refresh** to recalculate from the current data.

## 8.4 Viewing, filtering and drilling

On a dashboard, filters at the top narrow every widget. Selecting a chart element can drill into a lower level where configured. The information icon on a card shows how that number was calculated.

# 9. Dashboard templates

Open **Templates**. There are six ready-made starting points:

| Template | Required columns | Optional columns |
|---|---|---|
| **Sales** | Revenue (number), Product or category (text) | Quantity, Region/channel, Date |
| **Financial** | Amount (number), Account/department (text) | Cost, Period/date |
| **Marketing** | Results (number), Campaign (text) | Spend, Channel, Date |
| **Inventory** | Quantity on hand (number), Item (text) | Stock value, Warehouse/category, Date |
| **HR** | Department (text) | Status, Hire date, Salary/hours/score, Employee id |
| **Operations** | Output (number), Process/line (text) | Delay/defects, Status/shift, Date |

**How to use one**

1. Choose **Use template** on a card.
2. Pick the **project**, the **Excel file** and the **worksheet** (the file must already be processed).
3. **Match your columns.** Each slot lists only columns of a suitable type. Required slots are marked with `*`.
4. Choose **Preview** to see exactly which KPI cards and charts will be created, and which are **skipped** because an optional slot was left empty. Nothing is invented to fill a gap.
5. Choose **Create dashboard**. A new **draft** dashboard opens, built from your own data. You can then edit it in the builder like any other.

Notes: the template also saves its KPI cards as KPIs on that worksheet. If you apply a template twice, the second set of KPIs gets a number suffix such as "(2)" rather than failing. If creation fails, the KPIs created in that attempt are removed again.

# 10. Publishing and sharing

- **Draft / Published.** New dashboards are drafts. **Publish** marks a dashboard as ready; **Unpublish** takes it back.
- **Share with people.** Choose **Share**, add a user by e-mail and give them the **Viewer** or **Editor** role. You can change or remove access at any time.
- **Share with a link.** Create a public link, optionally protected by a password and an expiry (1 to 365 days). The link address is shown only once when you create it, so copy it then. You can pause, change or remove a link at any time. Public links expose only the dashboard you chose.
- Only the owner (or someone with manage rights) can change sharing. A private dashboard is never reachable by a public link unless you create one.

# 11. Exports

Choose **Export** on a dashboard (or open **Exports** to see earlier exports and download them again). Formats:

- **PDF** report, with layout *executive*, *standard* or *compact*, A4 or Letter, landscape or portrait, light or dark.
- **PowerPoint (.pptx)** presentation.
- **Excel (.xlsx)** with the underlying tables.
- **PNG** image of the dashboard or one widget (scale 1x, 2x or 3x).
- **CSV** of the displayed data or the underlying data.

You can export the whole dashboard, selected pages, or a single widget. Exports never need an AI key.

# 12. Your account and security

Open the account menu → **Account**.

- **Change password.**
- **Two-factor sign-in (TOTP).** Turn it on with an authenticator app (Microsoft Authenticator, Google Authenticator and similar): scan the QR code, enter the code, and **save your recovery codes** somewhere safe. Each recovery code works once. An administrator can reset two-factor for a user who is locked out.
- **Forgot password.** On the sign-in page choose the reset link and enter your e-mail. This only works if your administrator configured e-mail (SMTP) on the server.
- **Single sign-on (OIDC).** If your administrator configured an identity provider, a single sign-on button appears on the sign-in page.

# 13. Organizations and administration

- **Organizations** let a team own projects together. Members are either **admin** or **member**; removing a member also revokes dashboard shares that came from that membership.
- **Administrators** can see and manage users and review the audit log of security-relevant actions (sign-ins, password changes, sharing, exports, template use and similar).
- **Server settings** (administrators, in the server's `.env` or `config.env`): SMTP for password-reset e-mail, OIDC for single sign-on, `SECRET_KEY` (used to encrypt stored two-factor secrets; keep it and back it up), and the optional AI settings.

# 14. Optional AI features

AI is off unless your administrator enables it and supplies a key in the server configuration. The key is never entered in the browser and is never shown. If AI is off, the AI Builder page tells you so and the rest of NexaBI is unaffected.

# 15. Troubleshooting

| Problem | What to do |
|---|---|
| "Python not found" at start | Install Python 3.11+, tick *Add to PATH*, start again. |
| "Already running" | Close the other NexaBI window. |
| Browser says "forbidden" | Open NexaBI only through the launcher. |
| A worksheet shows the wrong columns | Open the worksheet's **Header** panel, set the correct header row and reprocess. |
| A template slot has no choices | Your worksheet has no column of that type. Check the column types on the Columns tab. |
| A template says a chart was skipped | An optional slot was left empty. Map it and preview again. |
| A ratio shows "no result" | The denominator is zero or empty; the explanation is on the card. |
| Password reset e-mail never arrives | E-mail is not configured on the server; ask your administrator. |
| Locked out after losing the authenticator | Use a recovery code, or ask an administrator to reset two-factor. |
| Anything else | Read the log in `<data folder>\logs\backend.log`. |

# 16. Known limits (version 0.9.0)

- The Windows `.exe` installer must be built on Windows and has not been tested by the authors.
- Single sign-on is OIDC only (no SAML) and was tested against a simulated provider, not a real one.
- Password-reset e-mail was tested against a test mail server, not a live provider.
- There is no code signing or automatic update.
- NexaBI has not been certified against any enterprise or compliance standard.

# 17. Glossary

**Worksheet** – one sheet of an uploaded workbook. **Column** – a field with an inferred type. **KPI** – a single calculated number. **Measure** – a reusable calculation. **Dimension** – a category or date you group by. **Slot** – a named place in a template that you fill with one of your columns. **Draft** – a dashboard only you (and people you shared with) can see. **Trace** – the record of how a number was calculated.
