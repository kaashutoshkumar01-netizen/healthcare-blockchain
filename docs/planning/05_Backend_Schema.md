# Backend schema

Generated from `backend/models.py` and the FastAPI routes, so it matches the code. Database: SQLite (`healthcare.db`). The ledger is a separate SQLite file (`ledger.db`).

## Tables

### `appointments`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id, required |
| doctor_id | INTEGER | -> users.id, required |
| slot | DATETIME | required |
| reason | VARCHAR | required |
| status | VARCHAR | required |
| created_at | DATETIME |  |
| updated_at | DATETIME |  |

### `consents`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id |
| doctor_id | INTEGER | -> users.id |
| status | VARCHAR |  |
| created_at | DATETIME |  |

### `contact_messages`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| name | VARCHAR | required |
| email | VARCHAR | required |
| message | VARCHAR | required |
| created_at | DATETIME |  |

### `deletion_requests`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INTEGER | -> users.id, required |
| patient_id | INTEGER |  |
| status | VARCHAR |  |
| created_at | DATETIME |  |
| completed_at | DATETIME |  |

### `disabled_users`

| Column | Type | Key / note |
|---|---|---|
| user_id | INTEGER | primary key, -> users.id |
| disabled_at | DATETIME |  |

### `emergency_access_events`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| request_id | INTEGER | -> emergency_access_logs.id, required |
| event_type | VARCHAR | required |
| details | VARCHAR |  |
| created_at | DATETIME | required |

### `emergency_access_logs`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id, required |
| doctor_id | INTEGER | -> users.id, required |
| reason | VARCHAR | required |
| status | VARCHAR | required |
| created_at | DATETIME | required |
| expires_at | DATETIME |  |
| reviewed_at | DATETIME |  |

### `emergency_clinicians`

| Column | Type | Key / note |
|---|---|---|
| user_id | INTEGER | primary key, -> users.id |
| enabled | INTEGER | required |

### `emergency_security_events`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| doctor_id | INTEGER | -> users.id, required |
| requested_id | INTEGER | required |
| event_type | VARCHAR | required |
| details | VARCHAR | required |
| created_at | DATETIME | required |

### `insurance_claims`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id, required |
| amount | FLOAT | required |
| description | VARCHAR | required |
| status | VARCHAR | required |
| decided_by | INTEGER | -> users.id |
| created_at | DATETIME |  |
| decided_at | DATETIME |  |

### `lab_results`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id, required |
| lab_user_id | INTEGER | -> users.id, required |
| test_name | VARCHAR | required |
| result | VARCHAR | required |
| created_at | DATETIME |  |

### `password_reset_tokens`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INTEGER | -> users.id, required |
| token_hash | VARCHAR | unique, required |
| expires_at | DATETIME | required |
| used | INTEGER | required |

### `patients`

| Column | Type | Key / note |
|---|---|---|
| patient_id | INTEGER | primary key |
| user_id | INTEGER | -> users.id, unique |
| name | VARCHAR |  |
| age | INTEGER |  |
| gender | VARCHAR |  |
| phone | VARCHAR |  |

### `prescriptions`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| patient_id | INTEGER | -> patients.patient_id, required |
| doctor_id | INTEGER | -> users.id, required |
| medication | VARCHAR | required |
| dosage | VARCHAR | required |
| status | VARCHAR | required |
| pharmacy_id | INTEGER | -> users.id |
| created_at | DATETIME |  |
| dispensed_at | DATETIME |  |

### `refresh_tokens`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| user_id | INTEGER | -> users.id, required |
| token_hash | VARCHAR | unique, required |
| expires_at | DATETIME | required |
| revoked | INTEGER | required |

### `research_admissions`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| source_row | INTEGER | unique, required |
| patient_name | VARCHAR |  |
| age | INTEGER |  |
| gender | VARCHAR |  |
| blood_type | VARCHAR |  |
| medical_condition | VARCHAR |  |
| admission_date | VARCHAR |  |
| doctor | VARCHAR |  |
| hospital | VARCHAR |  |
| insurance_provider | VARCHAR |  |
| billing_amount | VARCHAR |  |
| room_number | VARCHAR |  |
| admission_type | VARCHAR |  |
| discharge_date | VARCHAR |  |
| medication | VARCHAR |  |
| test_results | VARCHAR |  |

### `research_claims`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| claim_id | VARCHAR | unique, required |
| provider_id | VARCHAR |  |
| source_patient_id | VARCHAR |  |
| date_of_service | VARCHAR |  |
| billed_amount | VARCHAR |  |
| procedure_code | VARCHAR |  |
| diagnosis_code | VARCHAR |  |
| allowed_amount | VARCHAR |  |
| paid_amount | VARCHAR |  |
| insurance_type | VARCHAR |  |
| claim_status | VARCHAR |  |
| reason_code | VARCHAR |  |
| follow_up_required | VARCHAR |  |
| ar_status | VARCHAR |  |
| outcome | VARCHAR |  |

### `revoked_tokens`

| Column | Type | Key / note |
|---|---|---|
| jti | VARCHAR | primary key |
| expires_at | DATETIME | required |

### `token_cutoffs`

| Column | Type | Key / note |
|---|---|---|
| user_id | INTEGER | primary key, -> users.id |
| valid_after | FLOAT | required |

### `user_emails`

| Column | Type | Key / note |
|---|---|---|
| user_id | INTEGER | primary key, -> users.id |
| email | VARCHAR | unique, required |

### `users`

| Column | Type | Key / note |
|---|---|---|
| id | INTEGER | primary key |
| username | VARCHAR | unique |
| password | VARCHAR |  |
| role | VARCHAR |  |

## Ledger event (one block)

Every block holds one JSON event with **ids only**, never names, phone numbers, diagnoses or free text.

| Field | Meaning |
|---|---|
| type | CONSENT_GRANTED, CONSENT_REVOKED, ACCESS_GRANTED, ACCESS_DENIED, EMERGENCY_APPROVED, LAB_RESULT_ADDED, PRESCRIPTION_..., CLAIM_..., APPOINTMENT_REQUESTED / CONFIRMED / DECLINED / CANCELLED / COMPLETED / RESCHEDULED, DELETION_REQUESTED / COMPLETED, EMERGENCY_PERMISSION_ENABLED / DISABLED |
| patient_id, doctor_id (staff user id), role, action | who and what |
| appointment_id, claim_id, result_id, request_id | which row (the row itself stays in the database) |

Block fields: index, timestamp, patient_record (the event), previous_hash, nonce, hash (SHA-256).

## API routes (62)

Generated from the running app's OpenAPI description. Every route except register, login, refresh, forgot/reset password, contact and the public pages needs a valid token; role and consent rules are checked on the server (see `test_security_audit.py`).

| Method | Path |
|---|---|
| GET | `/` |
| GET | `/admin/charts` |
| GET | `/admin/contact-messages` |
| GET | `/admin/deletion-requests` |
| POST | `/admin/deletion-requests/{req_id}/complete` |
| GET | `/admin/emergency-log` |
| POST | `/admin/import-research` |
| GET | `/admin/stats` |
| GET | `/admin/users` |
| POST | `/admin/users` |
| POST | `/admin/users/{user_id}/disabled` |
| POST | `/admin/users/{user_id}/emergency` |
| POST | `/admin/users/{user_id}/password` |
| POST | `/appointments` |
| GET | `/appointments/slots` |
| POST | `/auth/change-password` |
| GET | `/auth/email` |
| PUT | `/auth/email` |
| POST | `/auth/forgot-password` |
| POST | `/auth/login` |
| POST | `/auth/logout` |
| POST | `/auth/refresh` |
| POST | `/auth/register` |
| POST | `/auth/reset-password` |
| POST | `/claims` |
| POST | `/contact` |
| GET | `/doctor/appointments` |
| POST | `/doctor/appointments/{appt_id}/decision` |
| GET | `/doctor/dashboard` |
| GET | `/doctor/patient/{patient_id}` |
| POST | `/doctor/prescriptions` |
| GET | `/doctor/prescriptions/{patient_id}` |
| GET | `/doctors` |
| POST | `/emergency-access` |
| GET | `/emergency-access/{request_id}/patient-record` |
| POST | `/grant-consent` |
| POST | `/insurance/claims/{claim_id}/decision` |
| GET | `/insurance/claims/{patient_id}` |
| POST | `/lab/results` |
| GET | `/lab/results/{patient_id}` |
| GET | `/ledger/blocks` |
| GET | `/ledger/status` |
| GET | `/my-consents` |
| GET | `/my/access-history` |
| GET | `/my/appointments` |
| POST | `/my/appointments/{appt_id}/cancel` |
| POST | `/my/appointments/{appt_id}/reschedule` |
| GET | `/my/claims` |
| GET | `/my/deletion-request` |
| POST | `/my/deletion-request` |
| GET | `/my/export` |
| GET | `/my/lab-results` |
| GET | `/my/prescriptions` |
| GET | `/patients` |
| POST | `/patients` |
| POST | `/pharmacy/dispense/{prescription_id}` |
| GET | `/pharmacy/prescriptions/{patient_id}` |
| GET | `/research/admissions` |
| GET | `/research/charts` |
| GET | `/research/claims` |
| POST | `/revoke-consent` |
| GET | `/staff` |
