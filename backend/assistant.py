"""HealthChain AI assistant: chat, image and short animated clips for every signed-in role.

Chat runs on free-tier AI APIs with automatic fallback (Groq first, then Gemini; Claude too if a key is set; see ai_providers.py).
API keys stay on the server; the browser never sees them.

Privacy rules (this is a health app):
  * The assistant is NOT connected to the database. It cannot see records, consents or other users. It only gets the conversation
    the user typed, plus a short description of the app and the user's role.
  * Obvious personal identifiers (e-mail, phone and long ID/card numbers) are replaced by [removed] before anything leaves the server.
  * Prompts and answers are not logged or written to the ledger.

Images: if IMAGE_API_URL + IMAGE_API_KEY point at an OpenAI-compatible images API it is used; otherwise the AI draws an SVG illustration.
Video: /assistant/video-plan returns a storyboard (AI-written when a provider is set, else built from the prompt); the browser draws the frames and records a real WebM video. No video model is called.
Medical images: /assistant/medical-image classifies/analyses a de-identified PNG/JPEG: local checks always, AI vision (Gemini or Anthropic) when configured. Educational, not a diagnosis.
"""
import base64
import os
import re
import threading
import time
import xml.etree.ElementTree as ET

import httpx

import ai_providers
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from models import User
from routers.authentication import get_current_user

router = APIRouter(prefix="/assistant", tags=["AI assistant"])

MAX_MESSAGES, MAX_CHARS = 20, 4000
CHAT_PER_MIN, MEDIA_PER_MIN = 15, 5
SVG_MAX = 60_000

APP_FACTS = """About the HealthChain app you are embedded in:
- Patients own their record. A patient grants or revokes consent per doctor (scopes and purpose); every grant, revoke and access is written to a hash-chained ledger and mirrored to a two-hospital Hyperledger Fabric network (Hospital A / Hospital B).
- Medical files are stored off-chain (IPFS, or MinIO); only their SHA-256 and a pointer are on-chain. Anyone can check a ledger block with the Verify proof page (Merkle proof recomputed in the browser; the root can also be anchored on an EVM chain such as Sepolia).
- Roles: patient (consent, my records, appointments, documents), doctor (patients who granted consent, appointments, emergency access that is always logged), admin (users, the Fabric dashboard with transaction/block proof, ledger status), plus lab, pharmacy and insurance.
- Fabric dashboard for every role: admin sees the whole network; patient, doctor, lab, pharmacy and insurance see "My records" (only records their consent allows), can access/transfer them, and see ledger activity with a block proof. A transfer is a chaincode transaction (RequestCrossBorderAccess): the chaincode checks the patient's on-chain consent and returns allowed or denied; BOTH outcomes are committed in a block (endorsed by several hospital peers, ordered by the Raft orderers, validated VALID by every peer). The hash is the SHA-256 computed by the backend at upload and stored by CreateMedicalRecord; the receiving hospital downloads the encrypted file, decrypts it and accepts it only if its SHA-256 equals the ledger hash. Blocks are hash-chained (each block header holds the previous block's hash), so editing history is detectable.
- Top navigation: Website, App, Fabric dashboard, Verify proof. There is no payment feature; never say the app takes payments.
You can explain how to use these features and the blockchain ideas behind them. You cannot see anyone's data and cannot perform actions in the app."""

SYSTEM = """You are the HealthChain Assistant. You help patients, doctors and admins use the app, and you also answer any other question the person asks (study, coding, writing, daily life, general knowledge) clearly and helpfully, in the person's own language (English, Hindi or Hinglish).
{facts}
Health questions: give general, educational information, never a diagnosis or a prescription, and tell the person to see a doctor; for an emergency tell them to call their local emergency number now. Do not ask for names, phone numbers, ID numbers or full medical histories, and ask people not to paste them. Be concise and friendly; use short lists only when they help.
The person you are talking to is a {role}."""

PHONE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{8,}\d)(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LONGNUM = re.compile(r"(?<!\d)\d{12,19}(?!\d)")

_hits: dict = {}
_lock = threading.Lock()


def _phone_or_keep(m) -> str:
    """Only strings with at least 10 digits that are not a date/time count as a phone or card number."""
    t = m.group(0)
    if sum(c.isdigit() for c in t) < 10 or re.match(r"\s*\d{4}-\d{2}-\d{2}", t):
        return t
    return "[removed]"


def redact(text: str) -> tuple[str, bool]:
    out = EMAIL.sub("[removed]", text)
    out = LONGNUM.sub("[removed]", out)
    out = PHONE.sub(_phone_or_keep, out)
    return out, out != text


def _limit(user_id: int, kind: str, per_min: int):
    now = time.time()
    with _lock:
        q = [t for t in _hits.get((user_id, kind), []) if now - t < 60]
        if len(q) >= per_min:
            _hits[(user_id, kind)] = q
            raise HTTPException(429, "Too many AI requests. Please wait a minute.", headers={"Retry-After": "30"})
        q.append(now)
        _hits[(user_id, kind)] = q


def reset_limits():
    with _lock:
        _hits.clear()


class Msg(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=MAX_CHARS)


LANGUAGES = {"en": "English", "hi": "Hindi", "kn": "Kannada", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "gu": "Gujarati"}


class ChatIn(BaseModel):
    messages: list[Msg] = Field(min_length=1, max_length=MAX_MESSAGES)
    language: str | None = Field(default=None, pattern="^(en|hi|kn|mr|ta|te|bn|gu)$")


class MediaIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=600)
    language: str | None = Field(default=None, pattern="^(en|hi|kn|mr|ta|te|bn|gu)$")


def _ask(system: str, messages: list[dict], max_tokens: int) -> tuple[str, str]:
    """Ask the configured AI providers in order (Groq, Gemini, ...) and fall back automatically. Returns (text, provider)."""
    try:
        return ai_providers.generate(system, messages, max_tokens)
    except ai_providers.NotConfigured:
        raise HTTPException(503, "The AI assistant is not configured on this server (set GROQ_API_KEY or GEMINI_API_KEY).")
    except ai_providers.AllFailed:
        raise HTTPException(502, "The AI services are busy right now. Please try again in a minute.")


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return {"chat": bool(ai_providers.order()), "providers": ai_providers.order(), "strategy": ai_providers.strategy(), "served": ai_providers.served(),
            "image": "provider" if os.environ.get("IMAGE_API_URL") and os.environ.get("IMAGE_API_KEY") else "ai-svg",
            "video": "browser-rendered", "medical_image": "ai-vision" if ai_providers.vision_order() else "local-checks-only"}


@router.post("/chat")
def chat(body: ChatIn, user: User = Depends(get_current_user)):
    if body.messages[-1].role != "user":
        raise HTTPException(422, "The last message must come from the user")
    if not ai_providers.order():
        raise HTTPException(503, "The AI assistant is not configured on this server (set GROQ_API_KEY or GEMINI_API_KEY).")
    _limit(user.id, "chat", CHAT_PER_MIN)
    flagged, msgs = False, []
    for m in body.messages:
        text, hit = redact(m.content)
        flagged |= hit
        msgs.append({"role": m.role, "content": text})
    while msgs and msgs[0]["role"] != "user":         # the API wants the first turn to be the user's
        msgs.pop(0)
    system = SYSTEM.format(facts=APP_FACTS, role=user.role)
    if body.language and body.language != "en":
        system += "\nThe person chose %s as their language: write your reply in %s." % (LANGUAGES[body.language], LANGUAGES[body.language])
    reply, provider = _ask(system, msgs, int(os.environ.get("ASSISTANT_MAX_TOKENS", "1200")))
    return {"reply": reply, "redacted": flagged, "provider": provider}


# ---------- images and animated clips ----------

_BAD_TAGS = {"script", "foreignobject", "iframe", "object", "embed", "audio", "video", "canvas"}


def sanitize_svg(text: str) -> str:
    """Keep drawing and animation, drop everything that can run code or fetch something."""
    m = re.search(r"<svg[\s\S]*</svg>", text, re.I)
    if not m or len(m.group(0)) > SVG_MAX:
        raise HTTPException(502, "The AI did not return a usable drawing. Try a simpler prompt.")
    src = re.sub(r"<!DOCTYPE[^>]*>|<!ENTITY[^>]*>", "", m.group(0), flags=re.I)
    try:
        root = ET.fromstring(src)
    except ET.ParseError:
        raise HTTPException(502, "The AI returned a broken drawing. Try again.")

    def local(tag):
        return tag.rsplit("}", 1)[-1].lower()

    def clean(el):
        for child in list(el):
            if local(child.tag) in _BAD_TAGS:
                el.remove(child)
            else:
                clean(child)
        for a in list(el.attrib):
            name, val = local(a), el.attrib[a].strip().lower()
            if name.startswith("on") or (name == "href" and not val.startswith("#")) or "javascript:" in val:
                del el.attrib[a]
            elif name == "style" and ("url(" in val and "url(#" not in val or "@import" in val):
                del el.attrib[a]
        if local(el.tag) == "style" and el.text:
            el.text = re.sub(r"@import[^;]*;?", "", el.text)
            el.text = re.sub(r"url\((?!\s*['\"]?#)[^)]*\)", "none", el.text, flags=re.I)

    if local(root.tag) != "svg":
        raise HTTPException(502, "The AI did not return a usable drawing.")
    clean(root)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    if not root.tag.startswith("{"):
        root.set("xmlns", "http://www.w3.org/2000/svg")
    out = ET.tostring(root, encoding="unicode")
    return out


def _svg_data_url(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


SVG_IMAGE = ("You draw clear, tasteful vector illustrations. Reply with ONE complete <svg> element only (viewBox=\"0 0 800 600\", "
             "no scripts, no external links, no text outside the svg).")
SVG_ANIM = ("You draw short looping animations as a single <svg> element (viewBox=\"0 0 800 600\") using SMIL <animate>/<animateTransform> "
            "or CSS keyframes inside <style>, 4 to 8 seconds, repeatCount=\"indefinite\". No scripts, no external links, "
            "no text outside the svg.")


def _provider_image(prompt: str) -> str | None:
    url, key = os.environ.get("IMAGE_API_URL", "").rstrip("/"), os.environ.get("IMAGE_API_KEY", "")
    if not (url and key):
        return None
    try:
        r = httpx.post(url + "/images/generations", timeout=120, headers={"Authorization": "Bearer " + key},
                       json={"model": os.environ.get("IMAGE_MODEL", "gpt-image-1"), "prompt": prompt, "n": 1, "size": "1024x1024"})
        item = r.json()["data"][0]
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        raise HTTPException(502, "The image service could not make the picture. Try again.")
    if r.status_code != 200:
        raise HTTPException(502, "The image service returned an error. Try again.")
    if item.get("b64_json"):
        return "data:image/png;base64," + item["b64_json"]
    if str(item.get("url", "")).startswith("https://"):
        try:
            img = httpx.get(item["url"], timeout=60)
            if img.status_code == 200 and len(img.content) < 6_000_000:
                return "data:image/png;base64," + base64.b64encode(img.content).decode()
        except httpx.HTTPError:
            pass
    raise HTTPException(502, "The image service returned no picture.")


@router.post("/image")
def image(body: MediaIn, user: User = Depends(get_current_user)):
    if not (os.environ.get("IMAGE_API_URL") and os.environ.get("IMAGE_API_KEY")):
        if not ai_providers.order():
            raise HTTPException(503, "The AI assistant is not configured on this server (set GROQ_API_KEY or GEMINI_API_KEY).")
    _limit(user.id, "media", MEDIA_PER_MIN)
    prompt, hit = redact(body.prompt)
    data = _provider_image(prompt)
    if data:
        return {"kind": "image", "source": "image-api", "data_url": data, "redacted": hit}
    text, provider = _ask(SVG_IMAGE, [{"role": "user", "content": "Illustration of: " + prompt}], 6000)
    return {"kind": "image", "source": "ai-svg", "provider": provider, "data_url": _svg_data_url(sanitize_svg(text)), "redacted": hit,
            "note": "Vector illustration drawn by the AI. For photo-style pictures the server needs IMAGE_API_URL and IMAGE_API_KEY."}


@router.post("/animation")
def animation(body: MediaIn, user: User = Depends(get_current_user)):
    if not ai_providers.order():
        raise HTTPException(503, "The AI assistant is not configured on this server (set GROQ_API_KEY or GEMINI_API_KEY).")
    _limit(user.id, "media", MEDIA_PER_MIN)
    prompt, hit = redact(body.prompt)
    text, provider = _ask(SVG_ANIM, [{"role": "user", "content": "Animated clip of: " + prompt}], 7000)
    return {"kind": "animation", "source": "ai-svg", "provider": provider, "data_url": _svg_data_url(sanitize_svg(text)), "redacted": hit,
            "note": "A short looping animated SVG clip, not a camera-style video. Realistic video needs a separate video-generation service."}


# ---------- video generation (storyboard from the server, frames rendered in the browser) ----------

VIDEO_SYSTEM = ("You write storyboards for short explainer videos. Reply with ONLY a JSON array of 3 to 5 scenes, each {\"title\": string up to 40 characters, "
                "\"text\": string up to 110 characters}. First scene introduces the topic, last scene summarises. Plain text only. Health topics are general "
                "education, never diagnosis or treatment advice.")


def _template_scenes(prompt: str) -> list[dict]:
    parts = [x.strip(" .") for x in re.split(r"[.!?\n;]+", prompt) if len(x.strip()) > 2][:4]
    if not parts:
        parts = [prompt.strip()]
    scenes = [{"title": "About this video", "text": prompt.strip()[:110]}]
    for i, t in enumerate(parts, 1):
        scenes.append({"title": "Point %d" % i, "text": t[:110]})
    scenes.append({"title": "In short", "text": (parts[0] if parts else prompt)[:110]})
    return scenes[:5]


def _scenes_from_ai(text: str) -> list[dict]:
    import json
    m = re.search(r"\[[\s\S]*\]", text)
    items = json.loads(m.group(0)) if m else []
    out = []
    for it in items[:5]:
        if isinstance(it, dict) and str(it.get("title", "")).strip() and str(it.get("text", "")).strip():
            out.append({"title": str(it["title"]).strip()[:40], "text": str(it["text"]).strip()[:110]})
    if len(out) < 2:
        raise ValueError("too few scenes")
    return out


@router.post("/video-plan")
def video_plan(body: MediaIn, user: User = Depends(get_current_user)):
    """Scenes for a short explainer video. The AI writes them when a provider is configured; otherwise they are built from the prompt.
    The browser draws the frames and records the video, so this works on every server."""
    _limit(user.id, "media", MEDIA_PER_MIN)
    prompt, hit = redact(body.prompt)
    scenes, source, provider = None, "template", None
    if ai_providers.order():
        lang = ("\nWrite the scenes in %s." % LANGUAGES[body.language]) if body.language and body.language != "en" else ""
        try:
            text, provider = ai_providers.generate(VIDEO_SYSTEM + lang, [{"role": "user", "content": "Topic: " + prompt}], 700)
            scenes, source = _scenes_from_ai(text), "ai"
        except (ai_providers.AllFailed, ValueError):
            scenes = None
    if not scenes:
        scenes, source, provider = _template_scenes(prompt), "template", None
    return {"kind": "video", "source": source, "provider": provider, "scenes": scenes, "redacted": hit,
            "note": ("Scenes written by the AI; " if source == "ai" else "Scenes built from your text; ") +
                    "the frames are drawn and recorded in your browser. This is an animated explainer, not camera-style video."}


# ---------- medical image classification and analysis ----------

MED_MAX_BYTES = 6_000_000
MED_SYSTEM = ("You are an educational assistant that describes medical images for learning. You never diagnose, never name a disease as the cause, "
              "and never advise treatment. State what is visible, how confident you are, and what a clinician would check. If the image is not a "
              "medical image, say so. If you see a name, ID or date burned into the image, say so first and do not repeat it.")
MED_CLASSIFY = ("Classify this image. Reply ONLY with JSON: {\"is_medical\": bool, \"modality\": one of [\"X-ray\",\"CT\",\"MRI\",\"ultrasound\","
                "\"ECG\",\"microscopy\",\"fundus/retina\",\"dermatology photo\",\"endoscopy\",\"other\",\"not medical\"], \"body_region\": string, "
                "\"confidence\": number 0 to 1, \"reason\": string under 200 characters}")
MED_ANALYZE = ("Describe this medical image for learning in under 180 words: image type and region, visible structures, image quality problems "
               "(rotation, exposure, artefacts, cut-off areas), anything a clinician would want to look at closely, and the limits of judging from a single picture. "
               "No diagnosis, no treatment advice.")


class MedicalIn(BaseModel):
    mode: str = Field(pattern="^(classification|analysis)$")
    image_b64: str = Field(min_length=100, max_length=9_000_000)
    confirm_deidentified: bool
    language: str | None = Field(default=None, pattern="^(en|hi|kn|mr|ta|te|bn|gu)$")


def local_image_checks(raw: bytes):
    """Returns (cleaned JPEG bytes without any metadata, facts dict). Pure local computation, nothing leaves the server."""
    import io
    import numpy as np
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(raw))
        fmt = im.format
        had_meta = bool(im.info.get("exif") or getattr(im, "text", None))
        im.load()
    except Exception:
        raise HTTPException(422, "That file is not a readable PNG or JPEG image.")
    if fmt not in ("PNG", "JPEG"):
        raise HTTPException(422, "Only PNG and JPEG images are accepted. Convert DICOM to PNG or JPEG without patient details first.")
    w0, h0 = im.size
    if w0 < 64 or h0 < 64 or w0 * h0 > 40_000_000:
        raise HTTPException(422, "The image is too small or too large (64 px minimum, 40 megapixels maximum).")
    im = ImageOps.exif_transpose(im).convert("RGB")
    if max(im.size) > 1280:
        im.thumbnail((1280, 1280))
    arr = np.asarray(im, dtype=np.float32)
    gray = arr.mean(axis=2)
    chroma = float(np.abs(arr[..., 0] - arr[..., 1]).mean() + np.abs(arr[..., 1] - arr[..., 2]).mean())
    hist, _ = np.histogram(gray, bins=64, range=(0, 255))
    p = hist / max(hist.sum(), 1)
    entropy = float(-(p[p > 0] * np.log2(p[p > 0])).sum())
    lap = gray[1:-1, 1:-1] * 4 - gray[:-2, 1:-1] - gray[2:, 1:-1] - gray[1:-1, :-2] - gray[1:-1, 2:]
    sharp = float(lap.var())
    mean, std = float(gray.mean()), float(gray.std())
    flags = []
    if mean < 40: flags.append("very dark (possible under-exposure)")
    if mean > 215: flags.append("very bright (possible over-exposure)")
    if std < 20: flags.append("low contrast")
    if sharp < 15: flags.append("soft or blurred")
    if min(w0, h0) < 256: flags.append("low resolution")
    b = np.concatenate([gray[:4].ravel(), gray[-4:].ravel(), gray[:, :4].ravel(), gray[:, -4:].ravel()])
    kind = ("grayscale, scan-like (typical of X-ray, CT, MRI or ultrasound)" if chroma < 6 else
            "colour photograph (typical of skin, wound, eye, endoscopy or microscopy images)")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)                        # re-encoding drops EXIF, ICC, text chunks and any other metadata
    facts = {"format": fmt, "width": w0, "height": h0, "megapixels": round(w0 * h0 / 1e6, 2), "grayscale": chroma < 6,
             "image_type_heuristic": kind, "mean_brightness": round(mean, 1), "contrast_std": round(std, 1),
             "histogram_entropy_bits": round(entropy, 2), "sharpness": round(sharp, 1), "dark_border": bool(b.mean() < 30),
             "metadata_removed": had_meta, "quality_flags": flags}
    return buf.getvalue(), facts


@router.post("/medical-image")
def medical_image(body: MedicalIn, user: User = Depends(get_current_user)):
    """Educational image classification / analysis. The picture is re-encoded (all metadata removed), held in memory only, never stored or
    logged. It leaves the server only when an AI vision provider (Gemini or Anthropic) is configured, and only after the user confirmed
    that it carries no patient identity. Not a diagnosis."""
    if not body.confirm_deidentified:
        raise HTTPException(422, "Please confirm that the image has no patient name, ID or date on it.")
    try:
        raw = base64.b64decode(body.image_b64, validate=True)
    except Exception:
        raise HTTPException(422, "The image data is not valid.")
    if len(raw) > MED_MAX_BYTES:
        raise HTTPException(413, "The image is too large (6 MB maximum).")
    _limit(user.id, "media", MEDIA_PER_MIN)
    clean, facts = local_image_checks(raw)
    out = {"kind": "medical-image", "mode": body.mode, "local": facts, "ai": None, "provider": None, "stored": False,
           "disclaimer": "Educational only. This is not a diagnosis. A qualified clinician must read the original image."}
    if not ai_providers.vision_order():
        out["note"] = "AI vision is not configured on this server (set GEMINI_API_KEY or ANTHROPIC_API_KEY). Showing the local image checks only."
        return out
    lang = ("\nWrite in %s." % LANGUAGES[body.language]) if body.language and body.language != "en" and body.mode == "analysis" else ""
    try:
        text, provider = ai_providers.generate_vision(MED_SYSTEM + lang, MED_CLASSIFY if body.mode == "classification" else MED_ANALYZE, clean, "image/jpeg", 700)
    except ai_providers.AllFailed:
        out["note"] = "The AI vision service is busy. Showing the local image checks only."
        return out
    out["provider"] = provider
    if body.mode == "classification":
        import json
        m = re.search(r"\{[\s\S]*\}", text)
        try:
            d = json.loads(m.group(0))
            out["ai"] = {"is_medical": bool(d.get("is_medical")), "modality": str(d.get("modality", ""))[:40], "body_region": str(d.get("body_region", ""))[:80],
                         "confidence": max(0.0, min(1.0, float(d.get("confidence", 0)))), "reason": str(d.get("reason", ""))[:240]}
        except (ValueError, TypeError, AttributeError):
            out["ai"] = {"text": text[:600]}
    else:
        out["ai"] = {"text": text[:1500]}
    return out
