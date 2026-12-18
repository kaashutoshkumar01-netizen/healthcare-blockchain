# Public launch guide (follow in order)

## 0. Decide what you are launching
**Launch it as a public demo with fake data only.** Every page now shows "Student demonstration project. Do not enter real health information."
Do **not** accept real patients' data yet. Reasons: no lawyer review, no outside security test, one SQLite file, in-memory rate limits, and health data falls under India's DPDP Act 2023. If you later want real data, fix those first (see section 7).

## 1. What you need
- A small server that runs Docker (any cheap VPS, 1 GB RAM is enough) with ports 80 and 443 open. I have not tested any specific host.
- A domain name, with an A record pointing at the server's IP address.
- Optional: an SMTP account (for password reset and appointment emails).

## 2. Put your details in (on your computer, before upload)
```
python frontend/set_domain.py https://your-domain
# edit frontend/js/config.js: CONTACT_EMAIL and CONTACT_ADDRESS
python frontend/build_pages.py
```
Edit `Caddyfile`: replace `app.example.com` with your domain. Edit `docker-compose.prod.yml`: set `APP_BASE_URL` to `https://your-domain` and `CORS_ORIGINS` to the same (only if you serve the page from another address).

## 3. Start it (on the server)
```
export HEALTHCARE_SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_hex(32))')   # save this value somewhere safe
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml exec backend python create_admin.py boss
```
Caddy fetches the HTTPS certificate by itself the first time (needs DNS to be correct).
If you restart the server later, use the **same** secret key, otherwise everyone is logged out.

## 4. Load the demo data
Open `https://your-domain/app/`, sign in as the admin, press **Import real datasets** (the synthetic research data), then create one doctor, lab, pharmacy and insurer account for visitors to try. Tell visitors the demo logins on the welcome page or in your post.

## 5. Check it worked (5 minutes)
- `http://your-domain` jumps to `https://`.
- `https://your-domain/docs` shows "Not Found" (production mode hides it).
- Sign in, book an appointment, open the charts.
- Run: `curl -sI https://your-domain/app/ | grep -i -E "strict-transport|content-security|x-frame"`: all three should appear.
- Test the contact form and see the message in the admin view.
- Submit the site to Google Search Console (optional) and upload `sitemap.xml`.

## 6. Keep it healthy
- **Backup daily:** the data lives in the `hb_data` Docker volume (`healthcare.db` and `ledger.db`). Copy both files off the server every day.
- **Updates:** every month run `pip-audit` and `npm audit`, rebuild with `docker compose ... up --build -d`.
- **Watch:** `docker compose logs -f backend` after launch. Failed logins and 429 responses show attacks.
- **Run one backend process only.** Rate limits are in memory, so more processes would each count separately.

## 7. Before accepting real patient data (not done, do not skip)
1. Lawyer reviews privacy and terms and the DPDP Act duties (consent notices, breach reporting, data-deletion times).
2. Outside penetration test.
3. Move from SQLite to a real database with automated backups; move rate limits to shared storage (for example Redis).
4. Real Hindi review; real device and Firefox testing.
5. A named person responsible for incidents, and a way to tell patients if something goes wrong.
