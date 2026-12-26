# Glassy OTP screen: analysis of the post, and what was built

## What the post shows (analysis)
| Part | In the post | In this project |
|---|---|---|
| Look | Dark glass card, blur, gold glowing border, corner brackets, gold swirl background | Same: `css/otp.css` (blurred glass, gold border and glow, corner brackets, gold-swirl backdrop) |
| Header | Key icon, "Verify OTP" with OTP in gold | Same, key drawn as SVG |
| Subtitle | "Enter the **4**-digit security code sent to your device" | **6**-digit, "sent to your email" |
| Digit boxes | 4 boxes, gold focus glow, caret | **6 boxes**, same focus glow, caret, filled state |
| Resend | "Didn't receive the code? Resend in 00:37" | Same, 30-second timer, then "Resend code" |
| Button | Gold "Verify & Proceed →" | Same |
| Verifying | Button turns to a spinner "Verifying Code…"; the digit tiles float and tilt like glass chips | Same: tiles float with staggered timing, spinner on the button |
| Stack | React + CSS + Framer Motion | Plain JavaScript + CSS (this project has no build step and a strict CSP). Same effects, no library |

## Beyond the post (what a real code screen needs)
- Type, paste (spaces and dashes ignored), Backspace goes back, arrow keys, Home/End, Enter submits.
- One-time-code autofill (`autocomplete="one-time-code"`) and a numeric keypad on phones.
- Wrong code: boxes shake, clear, focus returns to the first box, message is announced to screen readers.
- Right code: boxes turn green, "Verified", dialog closes.
- Esc closes (not while verifying). Reduced-motion users get no floating or shaking.
- Fits 320 px screens; axe WCAG 2.1 AA passes with the dialog open.
- Hindi text for every string.

## Where it is used
1. **Forgot password (real):** `index.html` -> "Forgot password?" -> enter email -> the server emails a link **and** a 6-digit code -> the code screen opens -> right code opens "Choose a new password".
2. (The standalone demo page `otp-demo.html` lives in the separate reel-extras zip.)
3. Reusable: `hbOtp.open({ length: 6, verify, resend })` can be used for any other step (for example a sign-in second factor later).

## Server side (so the 6 digits actually protect something)
| Rule | Detail |
|---|---|
| Code | `secrets.randbelow(10**6)`, 6 digits with leading zeros |
| Stored | Only a keyed HMAC-SHA256 (server secret + user id), never the code. A leaked database cannot be used to brute-force 1,000,000 possibilities offline |
| Lifetime | 10 minutes, single use |
| Tries | 5 wrong tries kill the code; new request replaces the old code |
| Rate limit | 10 verify tries per 5 minutes per address; 5 code requests per 5 minutes per address |
| Same answer | Unknown email, wrong code, expired, used: all return "That code is not correct or has expired" (no account guessing) |
| Disabled accounts | Cannot use a code |
| Result | A one-time reset token (the same kind the email link carries) -> `/auth/reset-password` |
| Ledger | Password reset by email is recorded (ids only); the code is never on the ledger |

Odds of guessing: 5 tries out of 1,000,000 = 0.0005% per code, and the address limit stops repeated requests.

## Tested
- `backend/test_otp.py`: 6-digit format, only a hash stored, wrong/missing/short/non-digit, no account enumeration, single use, 5-try lockout, replacement, expiry, disabled account, rate limit, and that the code really lets you set a new password.
- `e2e/ui_otp.py`: the full real flow (register with email, forgot password, code from the server log, new password, sign in).

## Honest limits
- Email only. There is no SMS, and email sending was tested in development mode (the code is written to the server log when no SMTP server is set).
- A 6-digit code is only as safe as the mailbox it goes to.
- Not a sign-in second factor yet; the screen is ready for it, the server step is not built.
- The React + Framer Motion version of the post was not built (no build step here).
