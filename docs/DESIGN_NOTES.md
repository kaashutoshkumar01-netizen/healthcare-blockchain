# Design notes (the three reference reels combined)

The three reels you sent are about making AI-built websites look designed instead of default:
1. a UI-component library plus a ready prompt that tells a coding agent to integrate a component,
2. palette-led page styles (dark neon, editorial, brown/chrome) with one strong hero,
3. a "UI/UX" skill that picks a style, a colour palette and a font pairing before any code.

What was applied here (no external library, no downloads, still plain HTML/CSS/JS):
- **Palette**: deep navy to medical green hero gradient, calm light/dark surfaces (`css/tokens.css`).
- **Font pairing**: serif display headings + system sans body, with Devanagari fallbacks for Hindi.
- **Motion**: cards rise in, buttons press, the logo chain flows; all switched off when the user asks for reduced motion.
- **Contrast**: white header text is 6.3:1 or better on the lightest gradient end (AA needs 4.5).
- **Phones/tablets**: `e2e/ui_devices.py` still passes on all 14 emulated profiles.

Not done: the reels' component library (21st.dev) and agent skill were not installed. The sandbox cannot reach them, and the frontend has no build step, so none were used.

## Round 2: the three reels combined into one design
- **Reel 1 (components)**: the page is built from a small set of reusable components (card, hero panel, stat/feature row, badge, table, toast), each defined once in `css/style.css` from tokens. Same idea as dropping a ready component into a site, without a library.
- **Reel 2 (palettes)**: four palettes switchable in the header: Clinical (default), Midnight, Editorial, Mocha. Each has a light and a dark version. Chosen palette is remembered per browser.
- **Reel 3 (design process)**: the choices were made as a system before styling: style (consent-first, calm, trustworthy), palette, font pairing (serif display + sans body), motion rules, accessibility rules.
- **UX**: sign-in is a split hero (what the product promises + the form), section headings have an accent bar, table rows highlight on hover, focus rings are visible, the toast slides in, phone layout stacks the hero above the form.
- **Checks**: `e2e/ui_contrast.py` (every palette x light/dark passes AA), `e2e/ui_devices.py` (14 emulated phone/tablet profiles), `e2e/ui_walkthrough.py` (all six roles, no JS errors), `npm run check` (every string has Hindi).

## Round 3: 3D website (`frontend/welcome.html`, open at `/app/welcome.html`)
- **3D hero**: a chain of five linked blocks with bright "events" travelling along it, drawn with three.js (`js/chain3d.js`). three.js is bundled in `vendor/` (MIT licence included), so it works offline with no CDN.
- **Responds to the user**: pointer parallax, scroll moves the camera, and the blocks recolour when the palette or light/dark theme changes.
- **3D UI**: role cards tilt toward the pointer (CSS perspective), sections reveal on scroll.
- **Safe fallbacks**: no WebGL -> still CSS picture; "reduce motion" -> still frame and no scroll effects; the animation pauses when the tab is hidden or off-screen.
- **Same system**: palettes, light/dark, Hindi, and the fonts all work on the website too. Linked from the app footer ("Website") and from the site back to the app.
- **Checked by `e2e/ui_welcome.py`**: canvas draws, scene animates, palette recolours it, Hindi, scroll reveal, tilt, no JS errors, reduced motion, and no sideways scroll on emulated phones/tablets. Emulated in Chromium with software WebGL; not tested on a real GPU, phone or Safari.

## Round 4 fixes
- The sign-in hero panel stayed visible after login (found by the WebKit test); it is now hidden outside the sign-in screen and `ui_launch_audit.py` checks it.
- Entrance animations no longer hide content if a browser does not run them (fill mode `backwards`).
- Added PNG/ICO/apple-touch icons and a web manifest; `python set_domain.py https://your.domain` replaces the placeholder domain everywhere; `js/config.js` has `CONTACT_EMAIL` / `CONTACT_ADDRESS` for the Contact page.
- `design-system.html` now shows palettes, the hero panel, field errors and the loading button.
- All e2e scripts re-run on the final build: walkthrough, patient transparency, sessions/reset, launch audit (77 checks), 3D website, devices, contrast, WebKit (Safari engine).

## Round 5: security headers
Pages under `/app` now send a Content-Security-Policy (`script-src 'self'`, no inline scripts), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer` and a restrictive Permissions-Policy. The design-system page's inline script moved to `js/design-system.js` to comply. `e2e/ui_launch_audit.py` checks the headers and fails on any CSP violation in the console. (Playwright's string waits need `bypass_csp` in the walkthrough, which is why the audit tests the CSP separately.)

## Round 6: site features and security pass
Added search, mobile menu, back-to-top, progress bar, FAQ, floating contact, copy button, password toggle, accessible confirm dialogs, print stylesheet. Touch targets are 44px on phones (the password "Show" button was too small and was fixed). See `LAUNCH_CHECKLIST.md` lists 4 and 5.

## Round 7: appointments and charts
Booking form with live free slots, appointment tables for patient and doctor, and four chart types (bar, donut/pie, line, histogram) drawn in plain SVG. See `CHARTS_AND_APPOINTMENTS.md`.
