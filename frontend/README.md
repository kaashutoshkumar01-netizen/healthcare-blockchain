# Frontend (plain HTML/CSS/JS, no build step)

Pages: `welcome.html` (3D website), `index.html` (the app, six roles), `privacy.html`, `terms.html`, `contact.html`, `licenses.html`, `404.html`, `design-system.html`. Details: ../docs/FRONTEND.md, ../DESIGN_NOTES.md, ../LAUNCH_CHECKLIST.md.

Also in the app: appointment booking (patient, doctor) and charts (`js/charts.js`: bar, donut/pie, line, histogram, plain SVG). See ../docs/CHARTS_AND_APPOINTMENTS.md. A demo banner shows on every page. To launch: ../LAUNCH_GUIDE.md.

## Option A: with the backend (simplest)
Start the backend (see ../docs/FRONTEND.md) and open http://localhost:8001/app/welcome.html (website) or /app/ (app).

## Option B: separate frontend server (tested)
1. Backend: `export CORS_ORIGINS="http://localhost:3000"` then `python -m uvicorn main:app --port 8001`
2. Edit `js/config.js`: `window.API_BASE = "http://localhost:8001";`
3. In this folder: `python -m http.server 3000` and open http://localhost:3000/welcome.html
(Register, login, 3D scene and the contact form were checked in this mode.)

## Useful commands
- `npm run check`: syntax + every visible string has a Hindi translation
- `python build_pages.py`: rebuild privacy/terms/contact/licences/404 from one template
- `python set_domain.py https://your.domain`: replace the placeholder domain (canonical, sitemap, robots)
- `e2e/`: browser tests (Playwright; WebKit script uses Selenium). three.js is bundled in `vendor/`, nothing loads from the internet.
