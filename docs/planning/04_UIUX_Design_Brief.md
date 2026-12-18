# 04 UI/UX design brief

## Principles
1. Trust first: calm colours, plain words, no dark patterns.
2. Show the proof: ledger status, "Who accessed my data".
3. One job per screen; the next step is always visible.
4. Works for everyone: keyboard, screen reader, reduced motion, phones.

## Look
- **Palettes:** Clinical (default), Midnight, Editorial, Mocha; each in light and dark (system or toggle). Tokens in `css/tokens.css`.
- **Type:** serif headings + system sans body (no downloads), Devanagari fonts for Hindi.
- **Chart colours:** `--c1..--c6`, text table under every chart ("Show data").
- **Notice:** every page shows "Student demonstration project. Do not enter real health information."

## Motion and 3D (all switch off for reduced motion)
Hover states, smooth loader bar, entrance reveal, tilt cards, parallax hero, 3D hash-chain on the welcome page, micro-interactions on buttons and toggles.

## Components
Header with menu (mobile), search (press /), theme and palette, language, back-to-top, scroll progress, FAQ, floating contact, confirm dialogs, toasts, tables with scroll regions, badges, charts (bar, donut/pie, line, histogram), mind map.

## Accessibility
Skip link, labelled fields, visible focus, 44 px touch targets, AA contrast in every palette, axe WCAG 2.1 AA on all pages and the three data views.

## Responsive
Tested from 320 px; 14 emulated phones and tablets; charts redraw to the container width.

## Copy
Short, concrete, no jargon without a line of explanation; Hindi translation table in `js/i18n.js` (machine-written, review needed).
