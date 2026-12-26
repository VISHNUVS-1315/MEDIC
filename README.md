# MEDKEY — connected healthcare prototype

A local, persistent prototype for a central administrator, approved hospitals and patients. Use synthetic data only. Not cleared for real patient records or clinical use.

## Start on Windows
1. Extract this ZIP. Double-click `SETUP.bat` and wait for installation (Python 3.10+ and internet required).
2. Double-click `START.bat`; on first start choose an admin password of at least 10 characters. Keep it safe. Admin signs in without a hospital code.
3. Open http://127.0.0.1:8000. Admin creates a hospital code and password. Sign out, then sign in as that hospital. Check a phone number and register a patient. Note the displayed UHID and chosen patient password.
4. Sign in as patient to see status. A second hospital can search the UHID and request access; patient approves or denies; patient can later revoke. The registering hospital retains access.

The backend uses PostgreSQL via `DATABASE_URL` and requires a private, persistent PostgreSQL database. No seeded demo data or fixed credentials are included. The admin password is used only when initializing a new database. Resetting an existing admin password is not implemented. The original Windows launchers do not configure DATABASE_URL; set it securely before starting.

## Start on Linux/macOS
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export MEDKEY_ADMIN_PASSWORD='choose-a-long-password'
uvicorn app:app --host 127.0.0.1 --port 8000
```
Run these commands from the extracted project directory. Set `DATABASE_URL` to the private PostgreSQL connection URI before starting; never commit it to Git.

## Patient Flutter app
`mobile/lib/main.dart` contains the patient-only Flutter source. With Flutter installed, run `flutter create .` inside `mobile`, then `flutter pub get` and `flutter run`. It uses the same backend. Android emulator uses `http://10.0.2.2:8000`; an actual phone needs the PC's LAN address, firewall permission and a server listening on the LAN (`--host 0.0.0.0`). This local HTTP setup is for synthetic testing only. Android's cleartext policy may need a debug-only network configuration for HTTP; production requires HTTPS. APK is not included.

## Implemented and limitations
Admin can add, activate and suspend hospitals and set the prefix for future IDs. Hospitals register patients, check exact phone matches, search IDs, request access, and add/view simple text records. Patients view status and approve/revoke access. PostgreSQL persists data; scrypt password hashes and expiring sessions are used. Phone matches are a warning and do not identify or merge people. IDs are randomly generated; an ID alone is not a credential. Searches can reveal whether an ID exists to a signed-in hospital; this needs stronger controls before deployment.

This is an early local prototype, not a production security system. No MFA, OTP, rate limiting, staff-level accounts, password resets, time-limited consent, emergency access, encryption at rest, healthcare integration, file upload, OCR, research export or compliance certification. Hospital-level accounts share one credential and the home hospital retains access. No real identity verification or universal identity matching. Hospital name/identity and patient data are user-entered and not clinically verified. Before real deployment, use HTTPS, hardened authentication, secure storage, privacy/legal review, clinician review, monitoring and independent security assessment.

## Hospital code generation
An administrator enters the hospital name, Indian state/union territory and district. The server assigns `IN-STATE-DISTRICT-NNN` with a transaction lock and generates an initial password, displayed only once. Existing hospital codes remain unchanged. District codes are MEDKEY internal codes, not official government codes. Selected common districts have short aliases; others use the normalized full district name. District spellings must be entered consistently. The system does not automatically verify facilities against the official Health Facility Registry. Do not treat an active account as proof of official verification. User-entered locations and codes can disclose registration location.

## Administrator hospital workspace
An authenticated admin can open a hospital's details to edit its displayed name, code and location, see its registered patient count, and reset its password. Changing the code changes hospital sign-in links. Passwords are hashed and cannot be viewed. A password reset revokes the hospital's existing sessions. From the admin panel, selecting a hospital workspace uses the existing admin session; actions are logged as administrative hospital access. Hospital users still sign in with their own credentials. Admin login remains required. This is a prototype and is not suitable for real patient information.
