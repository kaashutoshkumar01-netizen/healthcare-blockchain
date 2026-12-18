# Log in as people from the real datasets

Before this, the real datasets (`backend/datasets/real_data/`) fed only the research and benchmark tools. Nobody could log in as a person from them. Now one command creates accounts for every role.

## Make the accounts
```bash
cd backend
# classroom demo: one shared password, accounts listed on the login page
python seed_real_accounts.py --patients 40 --shared-password 'Demo-pass-12345' --demo-list
# real-looking server: a different random password per account, nothing listed, passwords only in a private file
python seed_real_accounts.py --patients 40 --out seeded_accounts.csv
```
Options: `--seed N` picks a different sample, `--no-grant` starts with nobody having access. Running it again skips people already made.

## What each login is
| Role | Account | From the data |
|---|---|---|
| Patient | `kimberly.gibbs.4137` (name + CSV line number) | name, age, gender, blood type, condition, medication, test result, hospital, billing amount |
| Doctor | `dr.rachael.lopez` | the admitting doctor of that row, and their hospital |
| Insurance | `ins.aetna` (5 exist: Aetna, Blue Cross, Cigna, Medicare, UnitedHealthcare) | the row's insurance provider |
| Claims | 3 per patient | 1 from the patient row (billing amount) + 2 from `healthcare_claims_transactions.xlsx` |
| Lab, pharmacy, admin | `lab.demo`, `pharmacy.demo`, `admin.demo` | **not from the data** (it has no such people) |

Each patient also gets a health summary (blood type, condition, medication, which also feeds Travel care), one lab result and one prescription by the admitting doctor.

## Consent is still the rule
With the default `--grant`, only what each role needs is granted, and each grant is written to the ledger like a normal one: doctor (demographics, labs, prescriptions), insurer (claims), lab (labs), pharmacy (prescriptions). Every other staff account is refused. A patient can take any of it back. Test proves a doctor cannot open another doctor's patient.

## Demo login list (optional)
Start the server with `DEMO_LOGIN=1 DEMO_PASSWORD='Demo-pass-12345'` and the login page shows "Demo accounts made from the real dataset" with a picker that fills the form. It is switched off in production (`APP_ENV=production`) and lists only accounts made with `--shared-password --demo-list`. It publishes a working password on purpose; use it only on a demo server with this synthetic data.

## Files
`backend/seed_real_accounts.py`, `backend/routers/demo.py`, `backend/models.py` (table `demo_accounts`), `backend/test_seed_real_accounts.py`, `e2e/ui_real_dataset_login.py`, `frontend` login picker, screenshots `screenshot_demo_login.png`, `screenshot_dataset_patient.png`.

## Honest limits
- The data says it is synthetic (Faker). These are not real patients, whatever the file is called. Names were cleaned to normal capitals (`JacksOn` becomes `Jackson`).
- The two files share no patient key, so the 2 claims per patient from the claims file are paired in order. That pairing is arbitrary.
- The data has no phone numbers (shows "not given"), no doses (stored as "not recorded in the dataset"), and no allergies.
- It makes a sample (40 by default), not all 55,500 people. 55,500 accounts would take hours of password hashing and add little.
- With `--shared-password`, everyone has the same password. Never use that on a server others can reach with anything real on it.
- `seeded_accounts.csv` holds passwords in plain text (file mode 600). Delete it after use.
