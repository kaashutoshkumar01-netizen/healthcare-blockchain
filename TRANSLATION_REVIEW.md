# Hindi translation review sheet

The Hindi text in `frontend/js/i18n.js` is **machine-written and has not been reviewed by a native speaker**.
Nobody on the team has signed it off. Use this sheet if you can get a Hindi speaker (a teacher, a relative) to check it.

## How to review (10 minutes)
1. Start the server, open `/app/`, choose **हिन्दी** in the language box.
2. Walk through the six screens (patient, doctor, lab, pharmacy, insurance, admin).
3. Trigger the server messages: wrong password, wrong consent, short password, etc.
4. Write corrections in the table below; the edit is one line per phrase in `i18n.js`.
5. Run `cd frontend && npm run check` and `cd backend && python -m pytest test_server_messages.py`.

## Terms used consistently (please confirm)
| English | Hindi used | Note |
|---|---|---|
| patient | मरीज़ | common in hospitals; "रोगी" is the formal alternative |
| consent | अनुमति | "सहमति" is the legal word |
| ledger | लेजर | transliterated |
| grant / revoke | अनुमति दें / वापस लें | |
| prescription | नुस्ख़ा | |
| pharmacy | फ़ार्मेसी | |
| claim | दावा | insurance claim |
| emergency access | आपातकालीन प्रवेश | |
| session | सत्र | |

## Sign-off
| Reviewer | Date | Changes made |
|---|---|---|
| (empty - not reviewed yet) | | |
