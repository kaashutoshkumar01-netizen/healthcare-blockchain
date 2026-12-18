# Appointments and charts: what was added and why

## Appointments
| Who | What they can do | Rule |
|---|---|---|
| Patient | Pick a doctor, a date and a free 30-minute slot (09:00 to 17:00), give a reason, book. See own list. Cancel or change the time while open (same doctor; the doctor confirms again). | Max 5 open. Next 90 days only. No double booking for a doctor or for the patient. |
| Doctor | See own requests (patient ID, time, reason, status). Confirm, decline, mark done. | Sees **no name or record**. Opening the record still needs the patient's consent. |
| Admin | Sees counts only (charts and the "appointments" stat). | Never reads an appointment. |
| Lab, pharmacy, insurer | Nothing. | They have no visits to book. |

Status flow: REQUESTED, then CONFIRMED or DECLINED. CONFIRMED then COMPLETED. The patient can cancel REQUESTED or CONFIRMED.

- Every change is a ledger block with ids only (`APPOINTMENT_REQUESTED/CONFIRMED/DECLINED/CANCELLED/COMPLETED`). The reason text stays in the database, never on the ledger. The patient sees these events in "Who accessed my data".
- Appointments are in "Download my data". When deletion is completed, open appointments are cancelled and the reason text is wiped.
- API: `GET /appointments/slots`, `POST /appointments`, `GET /my/appointments`, `POST /my/appointments/{id}/cancel`, `POST /my/appointments/{id}/reschedule`, `GET /doctor/appointments`, `POST /doctor/appointments/{id}/decision`.

## Charts: which type, where, and why
Drawn by `frontend/js/charts.js` (plain SVG, no outside library, works with the strict CSP, follows every palette and dark mode). Each chart has "Show data" with the same numbers as a table, so nothing depends on seeing colour.

| Type | Use it for | Where in the app |
|---|---|---|
| **Pie / donut** | Share of a whole, 2 to 6 groups | Admin: accounts by role. Patient and doctor: appointments by status. Pharmacy: prescriptions by status. Insurer: claims by status. Doctor research: gender, admission type, claim status |
| **Bar** | Compare counts across categories | Admin: appointments by status, emergency requests by status. Patient: who touched my record, by type. Doctor: booked appointments, next 14 days. Lab: results by test. Insurer: claim amounts. Doctor research: top 10 conditions (horizontal) |
| **Line** | A change over time | Admin: appointments requested per day. Patient: a lab value over time (when results contain numbers). Doctor research: admissions per month |
| **Histogram** | How values are spread (touching bars, equal ranges) | Doctor research: patient age, billing amount, claim billed amount |

Rules used: a pie only for parts of a whole; a line only when the x-axis is time; a histogram only for a number split into ranges; bars for everything else. Doctor research charts are computed on the server over all 55,500 admissions and 1,000 claims (synthetic data), not just the page on screen.

## Privacy of the charts
Chart data comes from `/admin/charts` (admin only) and `/research/charts` (doctor only). Both return counts and ranges only: no names, no phone numbers, no record contents. Patient, lab, pharmacy and insurer charts use data the user is already allowed to see on that screen.

## Tested
- `backend/test_appointments.py`: slots, every booking rule, role checks, transitions, cancel, privacy (doctor sees no name, booking does not open the record), ledger holds no reason text, export, deletion, chart endpoints and their role guards.
- `e2e/ui_appointments_charts.py`: patient books, cancels, books again; doctor confirms and completes; admin sees counts; all 8 research charts on the full dataset; phone width; accessibility (axe WCAG 2.1 AA) on the patient, doctor and admin views.

## Honest limits
- Slots are plain clinic time with no time zone; a real clinic would add one and a holiday calendar.
- Email notices go out only when the patient has an email on file and SMTP is set (otherwise they are only written to the server log, as with password reset). Only tested in dev mode. There are no reminders before the visit and no SMS.
- Rescheduling keeps the same doctor and sends the request back to REQUESTED for the doctor to confirm again.
- Patient lab-value line chart takes the first number in a free-text result, so it only fits simple results like "5.4 mmol/L".
- Charts are drawn in the browser; the Hindi chart titles are machine-written like the rest of the Hindi text.
