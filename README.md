# HBD Rental & HESCO Management System
Streamlit + Python + PostgreSQL | Currency: PKR | Time zone: Asia/Karachi

This is a new standalone application, not a modification of the existing
InfinityFree PHP/MySQL site. Its database starts empty. The application
does not pull data from that website. No accounts or subscriptions are created
by this package.

## IMPORTANT — evaluation only on free Streamlit Community Cloud
Use fictional project names, tenant details, amounts, and dedicated test
credentials. Streamlit Community Cloud terms restrict processing personal
information for commercial purposes and financial/sensitive information.
Do not upload real rental records, customer names, phone numbers, payment
references, bank data, or existing database dumps there. The demo banner
is a reminder, not a technical filter. For actual office deployment, use a
private self-hosted Streamlit server or approved business hosting with a
private PostgreSQL database, after independent security review and backup
planning. Do not disable browser security warnings.

## Free demo deployment (step by step)

### A. Create an isolated PostgreSQL database
1. Open https://supabase.com/dashboard and create a free project only if the
   free plan is available. Name it hbd-rental-demo. Use a dedicated database
   password and do not reuse any InfinityFree or office password.
2. In SQL Editor, create a new query. Open the included schema.sql file in a
   text editor, copy all contents and run it in SQL Editor. This creates the
   hbd schema and five tables. It does not delete data.
3. In the project dashboard, choose Connect, then Session pooler. Copy the
   connection parameters (host, port, database, user). These differ by project.
   Use the session pooler (usually port 5432) rather than a direct IPv6-only
   connection for cloud compatibility. Save the database password privately.
4. Keep the demo project separate from all other data. The standard demo
   connection may use the provider's elevated database account; never do that
   with production data. For production create a restricted runtime account
   with only the application table/sequence rights; leave schema ownership,
   backups and migration rights with a separate administrator.

### B. Put source on GitHub
1. Open https://github.com/new and create a private repository, e.g.
   hbd-rental-hesco. No paid option is required.
2. Extract the ZIP and upload the contents of hbd_streamlit (not the ZIP
   itself) to the repository root. app.py and requirements.txt must be at root.
3. Include .streamlit/config.toml and .gitignore; create these via GitHub
   Add file > Create new file if drag-and-drop skips hidden files.
4. Never commit .streamlit/secrets.toml, database credentials, admin
   passwords, database exports, or actual tenant data. The example secrets
   file contains placeholders only.

### C. Deploy the Streamlit web application
1. Open https://share.streamlit.io and sign in using GitHub.
2. Create an app from the existing repository. Select the main branch and
   app.py as the entry point. Use Python 3.12 if available.
3. In Advanced settings > Secrets paste the content of secrets.example.toml.
   Replace placeholders with the connection parameters from step A and a new
   unique minimum 12-character demo admin password. Do not send passwords in
   chat or screenshots. Keep demo_mode=true.
4. Click Deploy. The service assigns a URL ending in .streamlit.app.
   This source package is not itself a live website; your account creates
   the actual URL. Use the assigned URL rather than assuming a slug is free.
5. The app creates the first admin only if the users table is empty, using
   the private bootstrap secret. Sign in with the username and password set
   in secrets. There is no hard-coded default password.
6. Once initial admin is created, remove bootstrap_admin_password from the
   Streamlit Secrets settings. Existing logins continue working. Do not
   reset the database if sign-in fails. Check secrets and the users table.
7. Keep the app private if your plan permits; don't give external access to
   the demo credentials. If private deployment is not available, restrict
   access with in-app accounts and use invented data only.
8. If there is a connection error, check project status, pooler host, user
   suffix, port, password, SSL configuration, and schema import. Do not paste
   connection strings into public posts. Free-tier availability/limits may
   change; no uptime or backup guarantees are assumed.

Official references:
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
- https://supabase.com/docs/guides/database/psql
- https://streamlit.io/terms-of-use

## Local installation (no paid services)
Install Python 3.12 and PostgreSQL locally. Create a fresh test database;
connect with psql and import schema.sql using psql -f schema.sql.
From this directory:
    python -m venv .venv
    # Windows: .venv\Scripts\activate
    # macOS/Linux: source .venv/bin/activate
    python -m pip install -r requirements.txt
Copy secrets.example.toml to .streamlit/secrets.toml and fill in the test
database values. For local PostgreSQL use localhost and your test user,
database, password and port. Use SSL where configured; sslmode=disable is
only suitable for a strictly local isolated development database.
    streamlit run app.py
Open the URL printed in the terminal.

## Dummy-data workflow (manual acceptance test)
1. Sign in as admin. Register project DEMO — Hayat Training.
2. Register TEST-01, Ground, Fictional Tenant, rent 30,000, HESCO yes,
   fictional consumer DEMO-001, zero deposit and opening arrears, agreement
   starts on the first day of the selected month.
3. Billing & payments > Generate monthly rent: select same month and
   confirm. Generate again: expected zero new records.
4. Post HESCO Charge 10,000, select same billing month and posting date.
5. Post Rent Payment 20,000 and HESCO Payment 7,000, same month.
6. Dashboard and Reports: date range includes all postings. Expected:
   rent closing = 10,000; HESCO closing = 3,000; total = 13,000.
7. Individual ledger: Combined, Rent and HESCO. Verify opening / debit /
   credit / closing balances and download XLSX and PDF.
8. Sign out and back in; values persist. Create a dummy staff account and
   verify staff cannot access admin or audit pages; test another device.
9. For a correction test, admin can void the dummy HESCO Payment with
   a reason, then post the correct transaction again. Original remains
   in the audit log. Never void actual records for testing.

## Accounting rules / limits
- One active monthly charge per account per shop and month (database unique
  constraint). Opening arrears are separate and may be posted once per account.
- Monthly rent generation is one click, NOT a scheduled background job.
  Full rent for any month overlapping the agreement; no proration.
- HESCO amount is entered manually; no connection to the HESCO utility API.
- Posting date drives date-range accounting; bill month prevents duplicates.
  Opening arrears within selected dates are included in billed/charges.
- Partial collections and advances permitted. Cash/bank/other references.
  Gross outstanding and advances are shown separately from net balance.
- Security deposit is a reference field; not booked as rent or HESCO.
- Staff may register projects/shops, post entries and view reports.
  Admin additionally creates/disables accounts, resets passwords, sees audit
  and voids entries. No physical deletion in the app. Correction = void +
  repost. Void changes historical reports retrospectively; no closed-period
  lock, formal accounting journal reversal, or external audit certification.
- Registration uses one tenant per registered shop. Tenant turnover, rent
  changes, project edits, actual HESCO consumption integration, automated
  reminders and receipt numbering are not included. No import of prior PHP
  data. No app-store binary. Reports currently use English/basic Latin fonts;
  use Excel for fully editable Unicode names.
- Payment posts are not deduplicated by bank reference because a reference may
  legitimately cover several payments. Check amounts and references before
  posting; do not resubmit after a timeout without checking the ledger.
- PDF and Excel reports are generated in memory; export only when needed.

## Security and reliability
- Scrypt salted password hashes, per-account failed-login lock (5 failures,
  15 minutes), session expiry after 30 minutes inactivity / 8 hours maximum,
  per-operation role/account validation; password resets invalidate sessions.
- No public self-registration. No default passwords. Streamlit uses its
  built-in XSRF protection. Parameterized SQL and transactional writes.
- Database schema is outside public schema; public grants revoked. For
  production use a least-privilege dedicated role, enforce HTTPS and
  certificate verification (sslmode=verify-full with trusted CA), add
  perimeter rate limiting, MFA or trusted SSO, network access restrictions,
  monitor audit and rotate credentials. sslmode=require encrypts data but
  does not verify the server identity by default.
- Admin can reset other accounts; this is application-level authorization,
  not an independent tamper-evident audit service. DB administrators can
  modify stored records; external immutable audit backup is recommended.
- App runs on one shared database. Read reports can change while other users
  post entries; financial close, approval workflow and reconciliation require
  additional development. Use regular encrypted database backups and tested
  restores. Free services may sleep, pause, impose quotas or delete idle
  resources. Do not rely on free Community Cloud for actual office books.

## Automated tests
    python -m unittest discover -s tests -v
The core tests check arithmetic, cutoff/advance/void rules, password hash
verification, XLSX and PDF generation. UI smoke tests use a fake store.
For a real PostgreSQL integration test set HBD_TEST_DSN to a brand-new
isolated disposable PostgreSQL database; the test refuses to run if the
hbd schema exists. The test creates fictional records and verifies SQL
constraints, role restrictions, posting and audit. Never use a live DB.
