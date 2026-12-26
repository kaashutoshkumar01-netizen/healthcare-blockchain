"""Text generation for the AI assistant with automatic fallback between providers.

Default order: Groq, then Gemini (both have free tiers), then Anthropic if a key is set. A provider is skipped when its key is missing;
if one fails (timeout, rate limit, server error, blocked or empty answer) the next one is tried. Only when every configured provider
fails does the caller get an error.

Environment
  GROQ_API_KEY    [GROQ_MODEL=llama-3.3-70b-versatile]   [GROQ_BASE_URL]
  GEMINI_API_KEY  [GEMINI_MODEL=gemini-2.0-flash]        [GEMINI_BASE_URL]      (GOOGLE_API_KEY also accepted)
  ANTHROPIC_API_KEY [ASSISTANT_MODEL=claude-sonnet-5-5]  [ANTHROPIC_BASE_URL]
  AI_PROVIDER     first choice when AI_PROVIDERS is not set (default groq); the other configured providers follow as fallbacks
  AI_PROVIDERS    optional explicit order, e.g. "groq,gemini"
Nothing here logs prompts or answers. Error text from a provider is never passed on to the user.
"""
import base64
import threading
import os

import httpx

KNOWN = ("groq", "gemini", "anthropic")
TIMEOUT = 40


class NotConfigured(Exception):
    """No provider has an API key."""


class AllFailed(Exception):
    """Every configured provider failed."""


class ProviderError(Exception):
    pass


def _env(*names, default=""):
    for n in names:
        v = os.environ.get(n, "").strip()
        if v:
            return v
    return default


def _key(name: str) -> str:
    return {"groq": _env("GROQ_API_KEY"), "gemini": _env("GEMINI_API_KEY", "GOOGLE_API_KEY"), "anthropic": _env("ANTHROPIC_API_KEY")}[name]


def order() -> list[str]:
    """Providers in the order they will be tried (only those that have a key)."""
    explicit = [p.strip().lower() for p in os.environ.get("AI_PROVIDERS", "").split(",") if p.strip().lower() in KNOWN]
    if explicit:
        names = explicit
    else:
        first = os.environ.get("AI_PROVIDER", "groq").strip().lower()
        first = first if first in KNOWN else "groq"
        names = [first] + [p for p in KNOWN if p != first]
    seen, out = set(), []
    for n in names:
        if n not in seen and _key(n):
            seen.add(n)
            out.append(n)
    return out


def _post(url: str, headers: dict, body: dict) -> dict:
    try:
        r = httpx.post(url, json=body, headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError:
        raise ProviderError("network")
    if r.status_code != 200:
        raise ProviderError(f"http {r.status_code}")
    try:
        return r.json()
    except ValueError:
        raise ProviderError("unreadable")


def _groq(system, messages, max_tokens):
    base = _env("GROQ_BASE_URL", default="https://api.groq.com/openai/v1").rstrip("/")
    data = _post(base + "/chat/completions", {"Authorization": "Bearer " + _key("groq")},
                 {"model": _env("GROQ_MODEL", default="llama-3.3-70b-versatile"), "max_tokens": max_tokens,
                  "messages": [{"role": "system", "content": system}] + messages})
    try:
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, TypeError):
        raise ProviderError("shape")


def _gemini(system, messages, max_tokens):
    base = _env("GEMINI_BASE_URL", default="https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    model = _env("GEMINI_MODEL", default="gemini-2.0-flash")
    data = _post(f"{base}/models/{model}:generateContent", {"x-goog-api-key": _key("gemini")},     # key in a header, not in the URL
                 {"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages],
                  "generationConfig": {"maxOutputTokens": max_tokens}})
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
    except (KeyError, IndexError, TypeError):
        raise ProviderError("blocked or empty")


def _anthropic(system, messages, max_tokens):
    base = _env("ANTHROPIC_BASE_URL", default="https://api.anthropic.com").rstrip("/")
    data = _post(base + "/v1/messages", {"x-api-key": _key("anthropic"), "anthropic-version": "2023-06-01"},
                 {"model": _env("ASSISTANT_MODEL", default="claude-sonnet-5-5"), "max_tokens": max_tokens, "system": system, "messages": messages})
    try:
        return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text").strip()
    except (KeyError, TypeError):
        raise ProviderError("shape")


_CALL = {"groq": _groq, "gemini": _gemini, "anthropic": _anthropic}


def vision_order() -> list[str]:
    """Providers in use that can read an image here (Gemini and Anthropic; the Groq text model cannot)."""
    return [n for n in order() if n in ("gemini", "anthropic")]


def _gemini_vision(system, prompt, image, media_type, max_tokens):
    base = _env("GEMINI_BASE_URL", default="https://generativelanguage.googleapis.com/v1beta").rstrip("/")
    model = _env("GEMINI_MODEL", default="gemini-2.0-flash")
    data = _post(f"{base}/models/{model}:generateContent", {"x-goog-api-key": _key("gemini")},
                 {"systemInstruction": {"parts": [{"text": system}]},
                  "contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": media_type, "data": base64.b64encode(image).decode()}}]}],
                  "generationConfig": {"maxOutputTokens": max_tokens}})
    try:
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
    except (KeyError, IndexError, TypeError):
        raise ProviderError("blocked or empty")


def _anthropic_vision(system, prompt, image, media_type, max_tokens):
    base = _env("ANTHROPIC_BASE_URL", default="https://api.anthropic.com").rstrip("/")
    content = [{"type": "image", "source": {"type": "base64", "media_type": media_type, "data": base64.b64encode(image).decode()}},
               {"type": "text", "text": prompt}]
    data = _post(base + "/v1/messages", {"x-api-key": _key("anthropic"), "anthropic-version": "2023-06-01"},
                 {"model": _env("ASSISTANT_MODEL", default="claude-sonnet-5-5"), "max_tokens": max_tokens, "system": system,
                  "messages": [{"role": "user", "content": content}]})
    try:
        return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text").strip()
    except (KeyError, TypeError):
        raise ProviderError("shape")


_VISION = {"gemini": _gemini_vision, "anthropic": _anthropic_vision}


_lock = threading.Lock()
_turn = 0
_served: dict[str, int] = {}


def strategy() -> str:
    """spread (default): every configured provider is used at the same time, requests rotate across them and a failed one falls through to the next.
    failover: the first provider handles everything and the others are used only when it fails."""
    return "failover" if os.environ.get("AI_STRATEGY", "spread").strip().lower() == "failover" else "spread"


def _rotated(names: list[str]) -> list[str]:
    global _turn
    if strategy() == "failover" or len(names) < 2:
        return names
    with _lock:
        i = _turn % len(names)
        _turn += 1
    return names[i:] + names[:i]


def _count(name: str) -> None:
    with _lock:
        _served[name] = _served.get(name, 0) + 1


def served() -> dict[str, int]:
    with _lock:
        return dict(_served)


def generate_vision(system: str, prompt: str, image: bytes, media_type: str, max_tokens: int = 900) -> tuple[str, str]:
    names = vision_order()
    if not names:
        raise NotConfigured()
    for name in _rotated(names):
        try:
            text = _VISION[name](system, prompt, image, media_type, max_tokens)
        except ProviderError:
            continue
        if text:
            _count(name)
            return text, name
    raise AllFailed()


def generate(system: str, messages: list[dict], max_tokens: int = 1200) -> tuple[str, str]:
    """Return (text, provider_name). Tries each configured provider in order; raises NotConfigured or AllFailed."""
    names = order()
    if not names:
        raise NotConfigured()
    for name in _rotated(names):
        try:
            text = _CALL[name](system, messages, max_tokens)
        except ProviderError:
            continue
        if text:
            _count(name)
            return text, name
    raise AllFailed()
