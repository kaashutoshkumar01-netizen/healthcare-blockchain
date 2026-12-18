# 03 App flow

## Screens
Welcome (3D website) -> Sign in / Register -> role home -> Account (email, password) -> Ledger status. Extra pages: Privacy, Terms, Contact, Licences, 404.

## Flows
### Patient
1. Register (tick the consent notice) -> sign in -> create my record.
2. Grant access to one doctor/lab/pharmacy/insurer (or revoke). Each change is a ledger block.
3. Book an appointment: doctor, date, free slot, reason. Change time or cancel while open.
4. See who accessed my data (read back from the ledger), lab results, prescriptions, claims and my charts.
5. Download my data (JSON) or request deletion.

### Doctor
1. Sign in -> My appointments: confirm, decline, mark done (sees patient id and reason only).
2. Enter a patient id -> allowed only with consent; otherwise refused and logged.
3. Emergency: write a reason (needs admin-enabled permission) -> time-limited access -> patient sees it later.
4. Research data: eight charts and a paged table.

### Lab, pharmacy, insurer
Enter a patient id -> consent check -> add result / dispense / approve or reject claim -> ledger block. Charts of what is on screen.

### Admin
Create accounts, enable or disable users, reset passwords, turn emergency permission on or off, complete deletion requests, read contact messages, see count charts. Cannot open records.

## Permission matrix
| Action | Patient | Doctor | Lab | Pharmacy | Insurer | Admin |
|---|---|---|---|---|---|---|
| Own record | yes | with consent | with consent | with consent | with consent | no |
| Grant / revoke consent | yes (own) | no | no | no | no | no |
| Book appointment | yes | no | no | no | no | no |
| Confirm appointment | no | yes (own) | no | no | no | no |
| Add lab result | no | no | yes | no | no | no |
| Dispense | no | no | no | yes | no | no |
| Decide claim | no | no | no | no | yes | no |
| Create accounts | no | no | no | no | no | yes |
| Counts and charts | own | research | own screen | own screen | own screen | counts |

## Error and empty states
Wrong password (limit message), expired session (silent refresh then sign-in), no consent (403 shown as DENIED), empty lists ("No ... yet"), charts with no data ("No data yet").
