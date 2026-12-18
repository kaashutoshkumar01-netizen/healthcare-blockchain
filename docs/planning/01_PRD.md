# 01 Product Requirements Document (PRD)

## Problem
Health records are spread across hospitals, labs, pharmacies and insurers. Patients cannot see who looked at their data, cannot easily take access back, and cannot prove that a record or an access log was not altered later.

## Product in one line
A consent-first health-record system: nobody sees a record until the patient allows it, and every access, refusal and emergency is written to a tamper-evident, hash-chained ledger.

## Users
| User | Need |
|---|---|
| Patient | Own the record, grant or revoke access, see who accessed it, book visits, download or delete my data |
| Doctor | Open a patient record with consent, add prescriptions, handle emergencies, manage appointments |
| Lab | Add results for consenting patients |
| Pharmacy | See prescriptions and mark them dispensed |
| Insurer | Review and decide claims for consenting patients |
| Admin | Run accounts and see counts, without reading any record |

## Goals
1. No consent, no access (enforced on the server, tested).
2. A patient can always see who accessed the record.
3. The audit trail cannot be edited without detection.
4. Works on phone and desktop, English and Hindi, accessible (WCAG 2.1 AA).
5. A demo anyone can run in minutes.

## Non-goals (this version)
- Holding real patients' data in production
- Payments, e-prescription legal integration, video visits
- A public cryptocurrency blockchain

## Features by role
- **Patient:** register with consent notice, create record, grant/revoke per staff member, history, access log from the ledger, appointments (book, change, cancel), claims, download my data (JSON), request deletion, charts of my own data.
- **Doctor:** open record (consent), lab results and prescriptions, emergency access with reason, appointment confirm/decline/complete, research dashboard with charts.
- **Lab / Pharmacy / Insurer:** consent-gated read and write, with charts.
- **Admin:** accounts, enable emergency permission, deletion requests, contact messages, count charts.
- **Everyone:** sign in with short-lived tokens, password reset by email, theme and language choice, ledger status.

## Requirements (testable)
| ID | Requirement | Checked by |
|---|---|---|
| R1 | Staff reads or writes fail with 403 without consent and the refusal is logged | test_services_admin, test_security_audit |
| R2 | A patient can read only their own data (no IDOR) | test_security_audit |
| R3 | Admin cannot read patient records | test_services_admin |
| R4 | Appointment rules: slot, hours, no double booking, max 5 open | test_appointments |
| R5 | Ledger validates; any edit is detected | test_blockchain |
| R6 | Login brute force is limited | test_sessions, walkthrough |
| R7 | SQL injection attempts fail | test_security_audit |
| R8 | UI passes accessibility, contrast and device checks | e2e/ui_* |

## Success measures
All backend tests and browser tests pass; the six roles complete the demo walkthrough; the ledger shows Integrity VALID after it.

## Assumptions and risks
- Demo data is synthetic. Real data needs legal review (India DPDP Act 2023), an outside security test and a production database.
- Single ledger on one server in the web app; the multi-node network is a simulation.
- Hindi is machine-written and unreviewed.
