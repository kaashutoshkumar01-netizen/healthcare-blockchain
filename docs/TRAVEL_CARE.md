# Travel care: falling ill in another city, state or country

**Situation.** A patient travels, suddenly feels ill, and a doctor who has never seen them needs the important facts and, if the patient agrees, their reports.

## How it works
1. **Before or during the trip, the patient fills a health summary** (blood group, allergies, long-term conditions, medicines, emergency contact). Screen: *Travel care* on the patient page.
2. **The patient makes a travel code** (for example `2SPA-ZBG6-DQUH`): length of time (6 hours to 7 days), number of times it can be opened (1, 3 or 10), and optionally lab results, prescriptions and documents on top of the summary. The code is shown once. Only its hash is stored.
3. **The doctor treating them needs no account.** On the login page they open *Doctor treating a traveller*, enter the code, their name, licence number, hospital, city, state and country, and the reason. They see the summary and whatever else the patient allowed. They can download shared documents (checked against the ledger fingerprint) and write a note.
4. **The note comes back to the patient** with the place, hospital and licence number the doctor gave. It appears in *Doctors who treated me away from home*.
5. **The patient can cancel the code at any time.** It also stops by itself when time runs out or uses are used up.
6. **The ledger records** code created, opened, document read, note written, code cancelled. It holds ids, categories and the **country** only. City, hospital, names and medical text stay in the database.

Backend: `backend/routers/travel.py`. Tests: `backend/test_travel_care.py` (wrong code, expiry, use limit, revoke, scope limits, rate limit, no personal text on the ledger) and `e2e/ui_travel_care.py` (two real browsers). Screenshots: `screenshot_travel_patient.png`, `screenshot_travel_doctor.png`, `screenshot_travel_hindi.png`.

## What it does NOT do (say this plainly)
- **The doctor's identity is not verified.** Name and licence number are typed in and recorded; nobody checks them. The code is the key: anyone who has it can read what it covers until it expires. The patient should give it only to the person treating them and can cancel it afterwards. Sending a code over a public chat is a risk.
- **The health summary is self-reported.** No clinician has checked it. The doctor sees a notice saying so.
- **No translation of what the patient types.** Blood group is a fixed list; allergies, conditions and medicines are free text in whatever language the patient used. The screens are English and Hindi only (Hindi machine-written).
- **It does not connect to the foreign hospital's own record system.** The doctor reads it in this app. Another country's data-protection law, and who may use a patient's data there, has not been checked by a lawyer.
- **The doctor's note is a note, not an official prescription.** It is not added to the patient's prescription list.
- **A patient who is unconscious cannot make a code.** They must do it earlier. The older break-glass emergency access still exists, but only for doctors who have an account in this system.
- **Guess protection is basic.** The code has about 60 bits of randomness and 8 wrong tries lock an address for 5 minutes. The counter is per address and in memory unless `RATELIMIT_DB` is set; behind a shared proxy many users share one address.
- **Needs internet.** Nothing works offline.
- **Tested only** with the API tests and Chromium. Not tried on real phones, in another country, or with real doctors.

## Using it in the paper
"A travel-care feature lets a patient give a visiting clinician a time-limited, use-limited, revocable code that opens a self-reported health summary and optionally labs, prescriptions and documents. The clinician needs no account; their identity is self-declared and unverified, which is the main limitation. Access events are logged on the ledger with identifiers and country only."
