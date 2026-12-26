# Validation — dummy data only
- Python source compilation: passed.
- Six unit tests: passed (amount/date validation, password hashing, ledger arithmetic,
  summary arithmetic, advance/void/cutoff behavior, Excel/PDF output).
- Streamlit AppTest smoke test: passed on all seven admin pages including dashboard,
  projects/shops, billing/payments, ledger, reports, staff and audit/corrections.
  The smoke test uses a mocked store; it is not a live browser or DB test.
- Isolated PostgreSQL integration test: included but not executed successfully.
  Attempted local PostgreSQL startup was blocked by the execution environment's
  socket restrictions. No hosted database or deployment was created.
- Expected dummy accounting result: Rent 10,000 outstanding; HESCO 3,000;
  combined 13,000 PKR.
- Before deployment, complete the manual acceptance test using a new, isolated
  test database, then verify concurrent posting, export and backups.
