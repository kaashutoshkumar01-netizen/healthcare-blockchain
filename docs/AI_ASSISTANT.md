# AI assistant (chat, image, animation) with free providers and automatic fallback

A floating **Ask AI** button in the app opens a panel with three tabs. Code: `backend/ai_providers.py` (providers + fallback), `backend/assistant.py` (endpoints, privacy, limits), `frontend/js/assistant-widget.js` + `css/assistant.css` (panel).

## How the fallback works

1. Groq answers first. 2. If Groq fails (timeout, rate limit, server error, empty answer), Gemini is tried automatically. 3. Only if every configured provider fails does the user see one generic error ("AI services are busy, try again in a minute"). Nobody has to switch providers by hand.
A provider without an API key is skipped. Anthropic (Claude) is supported as a third option if `ANTHROPIC_API_KEY` is set; it is optional and paid.

## Setup (local or Railway)

| Variable | Meaning |
|---|---|
| `GROQ_API_KEY` | key from console.groq.com (free tier). Model: `GROQ_MODEL` (default `llama-3.3-70b-versatile`) |
| `GEMINI_API_KEY` | key from aistudio.google.com (free tier; `GOOGLE_API_KEY` also works). Model: `GEMINI_MODEL` (default `gemini-2.0-flash`) |
| `AI_PROVIDER` | first choice, default `groq`; the other configured providers become the fallbacks |
| `AI_STRATEGY` | `spread` (default): every configured key is used at the same time. Requests rotate across Groq, Gemini (and Anthropic) and a failing one falls through to the next. `failover`: only the first provider is used until it fails |
| `AI_PROVIDERS` | optional exact order, e.g. `groq,gemini`. Not needed |
| `ANTHROPIC_API_KEY` | optional third provider |
| `IMAGE_API_URL`, `IMAGE_API_KEY`, `IMAGE_MODEL` | optional real image generation (OpenAI-compatible images API) |

On Railway: Variables → add `GROQ_API_KEY` and `GEMINI_API_KEY` (keep `AI_PROVIDER=groq`), redeploy. Free-tier model names change over time: if a provider starts failing, change `GROQ_MODEL` / `GEMINI_MODEL` to a current one. Check `GET /assistant/status` (signed in): it lists the providers in the order they will be tried, never the keys.

## Tabs

| Tab | What it does |
|---|---|
| Chat | Answers questions about the app, blockchain and consent, and anything else (study, coding, writing, daily life) in English, Hindi or Hinglish. Health questions get general information only, no diagnosis |
| Image | A real generated picture if the image API variables are set; otherwise the AI draws a vector (SVG) illustration |
| Animation | A short looping animated SVG clip. **Not camera-style video**: realistic video needs a separate video-generation service, which this project does not call |

## Privacy and safety (health app)

* The assistant is **not connected to the database**: it cannot see records, consents or other users. It gets only the typed conversation, the user's role and a short description of the app.
* E-mails, phone numbers and 12-19 digit numbers become `[removed]` on the server before anything is sent; the user is told.
* Prompts and answers are not logged and not written to the ledger. Provider error text is never shown to users.
* **Free tiers: the provider may keep or use what is sent** (read Groq's and Google's current terms). That is why the panel tells users not to type names, numbers or medical history, and why patient data is never attached.
* Signed-in users only; 15 chat and 5 image/animation requests per user per minute; messages up to 4,000 characters and 20 turns.
* AI drawings are sanitised (scripts, `foreignObject`, external links, event handlers removed) and shown through `<img>`, where scripts cannot run. The UI uses `textContent`, never `innerHTML`.

## Tested / not tested

`test_assistant.py` (local stub for all three providers): Groq first, Gemini fallback on 429, generic 502 when all fail or Gemini blocks, order control (`AI_PROVIDER`, `AI_PROVIDERS`), request formats (Groq: Bearer + system message; Gemini: key in a header, `systemInstruction`, role `model`), redaction, validation, 401/503/429, SVG sanitising. The panel was driven in a real browser against a stub. **Not run against the real Groq or Gemini services** (no keys or internet in the build sandbox): after adding your keys, ask one question, then temporarily set a wrong `GROQ_API_KEY` and confirm Gemini still answers.


## Both keys at once
Set `GROQ_API_KEY` and `GEMINI_API_KEY`. With the default `AI_STRATEGY=spread`, two users asking at the same moment are served by different providers, and if one is rate limited the other answers. `GET /assistant/status` lists `providers`, `strategy` and how many answers each provider served since the server started (counts only, never keys). Image analysis rotates between Gemini and Anthropic (the Groq text model cannot read images). Tested with fake providers and 40 concurrent users (test_ai_spread.py); not tested with real keys.
