# better3-changes-only: what is in this zip and how to merge it

Unzip into the project folder you already deployed (reviewed + better-changes-only + better2-changes-only). It replaces 7 files and adds the rest. Nothing is deleted.

## 1. Travel care (new feature) - for someone who falls ill away from home
Read `docs/TRAVEL_CARE.md`. New: `backend/routers/travel.py`, `backend/test_travel_care.py`, `e2e/ui_travel_care.py`, 3 screenshots.
Changed: `backend/models.py` (3 new tables, created automatically at start-up; existing data untouched), `backend/main.py` (one router line), `backend/test_security_audit.py` (lists the 4 deliberately open /travel routes), `frontend/index.html`, `frontend/js/app.js`, `frontend/js/i18n.js` (Hindi), `frontend/css/style.css`.

## 2. Login as people from the real datasets - all roles
Read `docs/REAL_DATASET_LOGIN.md`. New: `backend/seed_real_accounts.py`, `backend/routers/demo.py`, `backend/test_seed_real_accounts.py`, `e2e/ui_real_dataset_login.py`. `backend/models.py`, `backend/main.py`, `backend/test_security_audit.py`, the login page and Hindi text also changed (same files as item 1). Quick start:
```
cd backend && python seed_real_accounts.py --patients 40 --shared-password 'Demo-pass-12345' --demo-list
DEMO_LOGIN=1 DEMO_PASSWORD='Demo-pass-12345' uvicorn main:app
```

## 3. Hyperledger Fabric with two hospitals (two organisations, two peers)
Read `hyperledger-fabric/native-network-2org/README.md` and `docs/FABRIC_TWO_ORG_RESULTS.md`. 15 checks passed and write speed was measured, **on one machine**. A two-machine run is not done.

## After merging
```
cd backend && python -m pytest -q          # expect 62 passed
cd ../frontend && node check_i18n.js       # expect "i18n coverage OK"
```
Restart the server (new tables are created on start).
