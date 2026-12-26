# What is left for you (I cannot do these from here)

Everything that can be built and tested here is done, including the book-based ledger proofs, backups, key splitting and the health check. These need a person or a real environment.

| # | What | How (about) | Time |
|---|---|---|---|
| 1 | Real domain and contact address | Run `python frontend/set_domain.py https://your-domain`, edit `CONTACT_EMAIL` and `CONTACT_ADDRESS` in `frontend/js/config.js`, then `python frontend/build_pages.py` | 10 min |
| 2 | Lawyer reads Privacy and Terms | Send `frontend/privacy.html` and `terms.html`. Ask about India's DPDP Act 2023 if real patients are used. The privacy page now has a Location section | outside |
| 3 | Hindi check | Send `TRANSLATION_REVIEW.md` and `frontend/js/i18n.js` to a Hindi speaker (machine-written, unreviewed) | outside |
| 4 | Real phone, real GPS and Firefox | Open the app on your phone (allow location once) and in Firefox, run the steps in `SHOW.md`. Firefox is not installed in my test environment, so only Chromium and WebKit were tested | 20 min |
| 5 | Go live with HTTPS | Edit `Caddyfile` (your domain), set SMTP variables so reset codes are emailed, then `docker compose -f docker-compose.prod.yml up --build -d`. Never run with a real certificate | 30 min |
| 6 | Secrets and backups | Set `HEALTHCARE_SECRET_KEY`, `LEDGER_SIGNING_KEY`, `BACKUP_KEY`; schedule `tools/backup.py`; save a signed anchor regularly; read `BACKUP_AND_KEYS.md` | 30 min |

Not built, on purpose (say these as future work): per-hospital signing keys, salted hashes for ledger ids, a rate-limit store shared across several machines (one machine with several workers is covered by `RATELIMIT_DB`), a managed database, hardware key storage, proof of authority or BFT consensus.

If you only show this to your teacher (no public launch), none of these are needed. Say the limits in `README.md` aloud instead.
For a public launch follow `LAUNCH_GUIDE.md` (demo with fake data only).
