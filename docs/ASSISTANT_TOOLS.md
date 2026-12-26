# AI assistant: composer, video generation and medical image tools (main app and Hyperledger dashboard)

One shared widget (`frontend/js/assistant-widget.js`, `css/assistant.css`) is used by both dashboards.

Composer: reply box with a "+" menu, a microphone (voice typing) and a wave button with a down arrow (language menu). No model or mode selector.
- "+" menu: Add photos or files (PNG/JPEG), Design system (opens the design system page), Image generation, Video generation, Medical image classification, Medical image analysis, Plugins (links to the built-in tools: Verify proof, Live ledger, Blockchain demo, Architecture 3D).
- Language: English, Hindi, Kannada, Marathi, Tamil, Telugu, Bengali, Gujarati. It sets the voice-typing language and the language of replies, video scenes and analysis text. Voice typing uses the browser's speech recognition (Chrome, Edge, Safari); Permissions-Policy now allows the microphone for this site only.
- The old "draw a picture" prompt and the Chat/Image/Animation tabs are gone.

Video generation (`POST /assistant/video-plan`): the server returns 3 to 5 scenes (written by the AI when a provider key is set, otherwise built from the prompt); the browser draws 1280x720 frames and records a real WebM video, with a player and a download link. It works without any AI key. It is an animated explainer, not camera-style generated footage. Needs Chrome, Edge or Firefox (MediaRecorder).

Medical image classification / analysis (`POST /assistant/medical-image`, educational, never a diagnosis):
- The browser shrinks the picture to a 1280 px JPEG (drops EXIF); the server re-encodes it again (drops all metadata), keeps it in memory only, never stores or logs it.
- The user must tick "no patient name, ID or date on it". Only PNG/JPEG; DICOM must be exported without patient details first.
- Local checks always run on the server: type heuristic (grayscale scan-like vs colour photo), size, brightness, contrast, sharpness, quality flags.
- If GEMINI_API_KEY or ANTHROPIC_API_KEY is set, the cleaned image is also sent to that vision model for classification (modality, body region, confidence) or a short description. Without a key the answer says so and shows the local checks only. The Groq text model cannot read images.
- Privacy note: this is the one assistant path where an image can leave the server (only to the configured AI provider). It is opt-in per image, de-identified by the user's confirmation and metadata removal, and rate limited (5 media requests per minute).

Dates on timestamps: tables and cards that showed a time only now show date and time (live ledger feed, Fabric "last check", dataset transfers, hospital transfers sent and received).

Tests: backend/test_assistant_media.py (language, video plan with/without AI, image validation, metadata removal before anything is sent, classification JSON, fallbacks, status). AI providers are faked there; no real key was used.
Browser check on both dashboards: menu entries, language menu, medical analysis and classification, refusal without the tick, and a real recorded 1280x720 WebM video that plays.
