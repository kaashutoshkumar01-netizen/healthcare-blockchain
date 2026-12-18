---
title: Healthcare Blockchain: project overview
markmap:
  colorFreezeLevel: 2
  maxWidth: 300
---

# Healthcare Blockchain

## Idea
- Patient owns the record
- No consent, no access
- Every access written to a ledger
- Ledger holds ids only

## Roles
- Patient
  - Record, consent, history, download, delete
  - Books appointments
- Doctor
  - Opens record with consent
  - Emergency access with reason
  - Confirms appointments
- Lab: results
- Pharmacy: dispense
- Insurance: claims
- Admin
  - Accounts, counts
  - Cannot read records

## Backend
- FastAPI + SQLAlchemy + SQLite
- Routers
  - Auth, consent, doctor, emergency
  - Services, appointments
  - Admin, compliance, charts
- Consent check in one place
- PyJWT 15 min + refresh 8 h

## Ledger
- SHA-256 hash pointers
- Proof of work, difficulty 2
- Validation: Integrity VALID
- Optional Hyperledger Fabric mirror
- Multi-node simulation

## Frontend
- Plain HTML, CSS, JS
- 3D website (three.js)
- Architecture map flat and 3D
- Charts: bar, pie, line, histogram
- Four palettes, dark mode, Hindi

## Security
- 19-point checklist applied
- Rate limits, honeypot, 1 MB body limit
- CSP, security headers, HSTS option
- IDOR and role tests
- SQL injection test

## Quality
- 46 backend tests
- Browser tests: Chromium, WebKit
- 14 emulated phones and tablets
- Accessibility WCAG 2.1 AA
- Contrast AA in 4 palettes x 2 themes

## Launch
- Public demo with fake data only
- Caddy + Docker sample (untested)
- Needs: domain, lawyer, Hindi review
