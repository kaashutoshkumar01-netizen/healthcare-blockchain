# Search, filters and location

## What was added
| Where | Feature | Who |
|---|---|---|
| Site header | Site search (press `/`) already existed; pages unchanged | everyone |
| Appointments card | **Search doctors** by name, clinic or city; **Sort by nearest**; **Find hospitals near me** | patient |
| My clinic card | Doctor may publish clinic name, city, latitude, longitude; "Use my current location" fills the point | doctor |
| Every table in the app | **Filter this table** box (rows hide as you type); admin user list also has a **role** filter | all roles |

## Location: what is and is not used
- Uses the browser's own location (GPS / Wi-Fi) through the standard `navigator.geolocation`. Only after a button press and the browser's permission prompt.
- **No Google Maps API, no API key, no map script.** "Find hospitals near me" opens a normal Google Maps search link in a new tab (`rel=noopener`); it needs no key and works on any host. An embedded map would need a key, a billing account and a CSP change, so it was not added.
- The patient's own location is used **only in the browser** (distance is worked out there). It is not sent to the server, not stored, not written to the ledger. A test checks that no request carries the coordinates.
- A doctor's published clinic point is public to signed-in patients, so the form says so. Doctors who do not fill it in are simply listed without distance.
- If the person refuses location, search by name or city still works.
- The privacy page has a new "Location" section. `Permissions-Policy` now allows geolocation for this site only (`geolocation=(self)`); camera and microphone stay blocked.

## Server
- Table `clinic_locations` (user id, clinic name, city, latitude, longitude). `GET/PUT /my/clinic` (doctor only; latitude -90..90, longitude -180..180, both or neither, text length limits). `GET /doctors` now returns the clinic fields.

## Tested
- `backend/test_places.py` (role guards, ranges, both-or-neither, list output) and the updated `test_frontend_api.py`: 48 backend tests pass.
- `e2e/ui_search_location.py`: fake GPS in Bengaluru; doctor saves a clinic with "Use my current location"; patient searches by city; sort by nearest puts the Bengaluru clinic first and Delhi is about 1,740 km; no coordinates in requests; hospital link opens with the right coordinates; denied permission shows a message; admin role and text filters; iPhone SE width.
- Hindi strings for every new label and message.

## Honest limits
- Distances are straight-line (as the crow flies), not road distance.
- Hospital results come from Google Maps in a new tab; this app does not hold a hospital list.
- GPS accuracy depends on the device; on a laptop it is often only city level.
- Real-phone GPS was not tested (the browser test fakes the position).
- Hindi is machine-written and unreviewed.
