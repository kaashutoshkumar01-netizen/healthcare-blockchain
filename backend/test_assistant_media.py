"""Assistant: reply language, video storyboard (works with and without an AI key) and medical image classification/analysis.
The AI provider calls are replaced by fakes; everything else (validation, metadata removal, local image checks, limits) is real."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, io, base64, json
sys.path.insert(0, sys.argv[1])
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY"): os.environ.pop(k, None)
from fastapi.testclient import TestClient
import main, assistant, ai_providers
from database import SessionLocal
from models import User
from auth import hash_password
from PIL import Image
import numpy as np
c = TestClient(main.app)
db = SessionLocal(); db.add(User(username="u1", password=hash_password("u" * 12), role="doctor")); db.commit(); db.close()
H = {"Authorization": "Bearer " + c.post("/auth/login", data={"username": "u1", "password": "u" * 12}).json()["access_token"]}
def reset(): assistant.reset_limits()
def png(gray=True, size=(300, 260)):
    a = (np.random.RandomState(1).rand(size[1], size[0]) * 255).astype("uint8")
    im = Image.fromarray(a, "L").convert("RGB") if gray else Image.fromarray(np.dstack([a, a[::-1], a // 2]).astype("uint8"), "RGB")
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
def jpeg_with_exif():
    im = Image.fromarray((np.random.RandomState(2).rand(200, 200, 3) * 255).astype("uint8"), "RGB")
    ex = Image.Exif(); ex[0x010F] = "SecretScannerMaker"; ex[0x0132] = "2026:01:01 10:00:00"
    b = io.BytesIO(); im.save(b, "JPEG", exif=ex); return b.getvalue()
b64 = lambda raw: base64.b64encode(raw).decode()

# ---- language: the chosen language reaches the system prompt; an unknown code is rejected
seen = {}
def fake_generate(system, messages, max_tokens=1200):
    seen["system"] = system; return "namaste", "fake"
os.environ["GROQ_API_KEY"] = "x"; ai_providers.generate = fake_generate
r = c.post("/assistant/chat", json={"messages": [{"role": "user", "content": "hello"}], "language": "hi"}, headers=H); assert r.status_code == 200, r.text
assert "Hindi" in seen["system"]
r = c.post("/assistant/chat", json={"messages": [{"role": "user", "content": "hello"}], "language": "xx"}, headers=H); assert r.status_code == 422
reset(); c.post("/assistant/chat", json={"messages": [{"role": "user", "content": "hello"}]}, headers=H); assert "chose" not in seen["system"]

# ---- video storyboard: AI scenes, bad AI output falls back, and no key at all still works
reset()
ai_providers.generate = lambda s, m, t=700: ('[{"title":"Consent","text":"The patient decides who sees records."},{"title":"Ledger","text":"Every access is logged."},{"title":"Proof","text":"Anyone can verify a hash."}]', "fake")
r = c.post("/assistant/video-plan", json={"prompt": "How consent works"}, headers=H).json(); assert r["source"] == "ai" and len(r["scenes"]) == 3, r
reset(); ai_providers.generate = lambda s, m, t=700: ("sorry, no json here", "fake")
r = c.post("/assistant/video-plan", json={"prompt": "How consent works. Every access is logged. Hashes prove integrity."}, headers=H).json(); assert r["source"] == "template" and 3 <= len(r["scenes"]) <= 5, r
reset(); os.environ.pop("GROQ_API_KEY")
r = c.post("/assistant/video-plan", json={"prompt": "Call me on +91 98765 43210 about consent. It is logged."}, headers=H).json()
assert r["source"] == "template" and r["redacted"] and "98765" not in json.dumps(r), r
assert c.post("/assistant/video-plan", json={"prompt": "hi"}, headers=H).status_code == 422

# ---- medical image: validation
reset()
good = {"mode": "classification", "image_b64": b64(png()), "confirm_deidentified": True}
assert c.post("/assistant/medical-image", json={**good, "confirm_deidentified": False}, headers=H).status_code == 422
assert c.post("/assistant/medical-image", json={**good, "image_b64": "!" * 200}, headers=H).status_code == 422
assert c.post("/assistant/medical-image", json={**good, "image_b64": b64(b"not an image at all" * 20)}, headers=H).status_code == 422
assert c.post("/assistant/medical-image", json={**good, "mode": "diagnose"}, headers=H).status_code == 422
assert c.post("/assistant/medical-image", json=good).status_code == 401
gif = io.BytesIO(); Image.new("RGB", (100, 100)).save(gif, "GIF")
assert c.post("/assistant/medical-image", json={**good, "image_b64": b64(gif.getvalue())}, headers=H).status_code == 422
# ---- local checks only (no vision provider)
r = c.post("/assistant/medical-image", json=good, headers=H).json()
assert r["ai"] is None and r["stored"] is False and "local image checks only" in r["note"] and r["local"]["grayscale"] is True and "scan-like" in r["local"]["image_type_heuristic"], r
rc = c.post("/assistant/medical-image", json={**good, "image_b64": b64(png(gray=False))}, headers=H).json()
assert rc["local"]["grayscale"] is False and "colour" in rc["local"]["image_type_heuristic"]
dark = io.BytesIO(); Image.new("RGB", (300, 300), (5, 5, 5)).save(dark, "PNG")
rd = c.post("/assistant/medical-image", json={**good, "image_b64": b64(dark.getvalue())}, headers=H).json()
assert any("dark" in f for f in rd["local"]["quality_flags"]) and any("contrast" in f for f in rd["local"]["quality_flags"]), rd
# ---- EXIF is removed before anything leaves the server
reset(); sent = {}
def fake_vision(system, prompt, image, media_type, max_tokens=900):
    sent.update(image=image, system=system, prompt=prompt, mt=media_type)
    return ('{"is_medical": true, "modality": "X-ray", "body_region": "chest", "confidence": 0.82, "reason": "grayscale projection"}' if "Classify" in prompt else "A grayscale image. No diagnosis."), "fake"
os.environ["GEMINI_API_KEY"] = "x"; ai_providers.generate_vision = fake_vision
r = c.post("/assistant/medical-image", json={**good, "image_b64": b64(jpeg_with_exif())}, headers=H).json()
assert r["local"]["metadata_removed"] is True, r
got = Image.open(io.BytesIO(sent["image"])); assert not got.getexif() and "exif" not in got.info and b"SecretScannerMaker" not in sent["image"]
assert r["provider"] == "fake" and r["ai"]["modality"] == "X-ray" and r["ai"]["confidence"] == 0.82 and "disclaimer" in r and "not a diagnosis" in r["disclaimer"].lower()
assert "never diagnose" in sent["system"] and sent["mt"] == "image/jpeg"
reset(); r = c.post("/assistant/medical-image", json={**good, "mode": "analysis", "language": "hi"}, headers=H).json()
assert r["ai"]["text"].startswith("A grayscale") and "Hindi" in sent["system"], r
reset(); ai_providers.generate_vision = lambda *a, **k: ("free text, not JSON", "fake")
r = c.post("/assistant/medical-image", json=good, headers=H).json(); assert r["ai"] == {"text": "free text, not JSON"}
reset()
def busy(*a, **k): raise ai_providers.AllFailed()
ai_providers.generate_vision = busy
r = c.post("/assistant/medical-image", json=good, headers=H).json(); assert r["ai"] is None and "busy" in r["note"]
# ---- status reports what is real
st = c.get("/assistant/status", headers=H).json(); assert st["video"] == "browser-rendered" and st["medical_image"] == "ai-vision", st
print("OK")
'''
def test_assistant_media():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=300)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]
