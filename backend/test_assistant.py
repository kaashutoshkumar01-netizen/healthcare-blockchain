"""AI assistant: provider fallback (Groq -> Gemini -> Anthropic), request formats, privacy redaction, validation, limits, SVG sanitising.
The providers are replaced by one local stub server, so no keys or internet are needed (a real-key check is in docs/AI_ASSISTANT.md)."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

CODE = r'''
import os, sys, json, threading, base64
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, sys.argv[1]); os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
seen = []; mode = {"groq": "ok", "gemini": "ok", "anthropic": "ok"}
SVG_BAD = '<svg viewBox="0 0 10 10"><script>alert(1)</script><circle cx="5" cy="5" r="3" onclick="x()"/><a href="https://evil.test"><rect width="2" height="2"/></a><foreignObject><div/></foreignObject><animate attributeName="r" from="1" to="3" dur="2s" repeatCount="indefinite"/></svg>'
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        who = "groq" if "/groq/" in self.path else "gemini" if "/gemini/" in self.path else "anthropic"
        seen.append({"who": who, "path": self.path, "h": {k.lower(): v for k, v in self.headers.items()}, "body": body})
        m = mode[who]
        if m == "429": self.send_response(429); self.end_headers(); self.wfile.write(b"rate limited sk-secret"); return
        sysmsg = body["messages"][0]["content"] if who == "groq" else body["systemInstruction"]["parts"][0]["text"] if who == "gemini" else body["system"]
        text = SVG_BAD if "svg" in sysmsg.lower() else "answer from " + who
        if who == "groq": out = {"choices": [{"message": {"content": text}}]}
        elif who == "gemini": out = {"candidates": [{"content": {"parts": [{"text": "" if m == "empty" else text}]}}]} if m != "blocked" else {"promptFeedback": {"blockReason": "SAFETY"}}
        else: out = {"content": [{"type": "text", "text": text}]}
        raw = json.dumps(out).encode()
        self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(raw)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = "http://127.0.0.1:%d" % srv.server_port
os.environ.update(GROQ_BASE_URL=U + "/groq/openai/v1", GEMINI_BASE_URL=U + "/gemini/v1beta", ANTHROPIC_BASE_URL=U + "/anthropic")
for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "AI_PROVIDER", "AI_PROVIDERS"): os.environ.pop(k, None)

from fastapi.testclient import TestClient
import main, assistant, ai_providers
from database import SessionLocal
from models import User
from auth import hash_password
c = TestClient(main.app)
db = SessionLocal(); db.add(User(username="pat1", password=hash_password("p" * 12), role="patient")); db.commit(); db.close()
H_ = {"Authorization": "Bearer " + c.post("/auth/login", data={"username": "pat1", "password": "p" * 12}).json()["access_token"]}
msg = lambda t: {"messages": [{"role": "user", "content": t}]}
chat = lambda t="Consent kya hai?": c.post("/assistant/chat", json=msg(t), headers=H_)
def reset(**kw):
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY", "AI_PROVIDER", "AI_PROVIDERS"): os.environ.pop(k, None)
    os.environ.update(kw); mode.update(groq="ok", gemini="ok", anthropic="ok"); seen.clear(); assistant.reset_limits()

assert c.post("/assistant/chat", json=msg("hi")).status_code == 401
reset(); assert chat().status_code == 503                                                   # no keys at all
assert c.get("/assistant/status", headers=H_).json()["chat"] is False

# only Gemini configured -> Gemini; request format
reset(GEMINI_API_KEY="gm-key"); r = chat("Mera number 98765 43210 aur mail a.b@x.com hai. Consent kya hai?")
assert r.status_code == 200 and r.json()["reply"] == "answer from gemini" and r.json()["provider"] == "gemini" and r.json()["redacted"] is True, r.text
g = seen[-1]; assert g["h"].get("x-goog-api-key") == "gm-key" and "gm-key" not in g["path"] and ":generateContent" in g["path"]
assert g["body"]["contents"][0]["role"] == "user" and "patient" in g["body"]["systemInstruction"]["parts"][0]["text"]
sent = json.dumps(g["body"]); assert "98765" not in sent and "a.b@x.com" not in sent and "[removed]" in sent
assert "gm-key" not in r.text

# both configured -> Groq first (OpenAI-style request)
reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key"); r = chat()
assert r.json()["provider"] == "groq" and [s["who"] for s in seen] == ["groq"]
q = seen[-1]; assert q["h"]["authorization"] == "Bearer gq-key" and q["body"]["messages"][0]["role"] == "system" and q["body"]["messages"][-1]["content"] == "Consent kya hai?"
assert c.get("/assistant/status", headers=H_).json()["providers"] == ["groq", "gemini"]

# Groq rate-limited -> Gemini answers automatically
reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key"); mode["groq"] = "429"; r = chat()
assert r.status_code == 200 and r.json()["provider"] == "gemini" and [s["who"] for s in seen] == ["groq", "gemini"], r.text
# Groq fails AND Gemini blocked/empty -> one generic 502, nothing leaked
for bad in ("blocked", "empty"):
    reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key"); mode.update(groq="429", gemini=bad); r = chat()
    assert r.status_code == 502 and "secret" not in r.text and "key" not in r.text.lower().replace("rate", ""), r.text
# order controls
reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key", AI_PROVIDER="gemini"); assert chat().json()["provider"] == "gemini"
reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key", AI_PROVIDERS="gemini,groq"); mode["gemini"] = "429"; assert chat().json()["provider"] == "groq"
reset(GROQ_API_KEY="gq-key", ANTHROPIC_API_KEY="an-key"); mode["groq"] = "429"; r = chat(); assert r.json()["provider"] == "anthropic"
assert seen[-1]["h"]["x-api-key"] == "an-key" and seen[-1]["h"]["anthropic-version"] == "2023-06-01"

# validation
reset(GROQ_API_KEY="gq-key")
bad = [{"messages": []}, {"messages": [{"role": "system", "content": "x"}]}, {"messages": [{"role": "user", "content": "x" * 4001}]},
       {"messages": [{"role": "user", "content": "a"}] * 21}, {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]}]
for b in bad: assert c.post("/assistant/chat", json=b, headers=H_).status_code == 422, b

# image + animation through the same fallback chain; sanitised, still animated
reset(GROQ_API_KEY="gq-key", GEMINI_API_KEY="gm-key"); mode["groq"] = "429"
for path in ("/assistant/image", "/assistant/animation"):
    j = c.post(path, json={"prompt": "a heart with a shield"}, headers=H_).json()
    svg = base64.b64decode(j["data_url"].split(",", 1)[1]).decode()
    assert j["data_url"].startswith("data:image/svg+xml;base64,") and j["provider"] == "gemini"
    assert "script" not in svg and "onclick" not in svg and "evil.test" not in svg and "foreignObject" not in svg and "<circle" in svg and "animate" in svg, svg
assert "not a camera-style video" in j["note"] and c.post("/assistant/image", json={"prompt": "ab"}, headers=H_).status_code == 422
# rate limit
reset(GROQ_API_KEY="gq-key")
codes = [chat("q%d" % i).status_code for i in range(17)]; assert codes[:15] == [200] * 15 and codes[15] == 429, codes
# redaction unit checks
assert assistant.redact("card 4111 1111 1111 1111 ok")[1] and assistant.redact("Consent kya hai?")[1] is False and assistant.redact("2026-12-11 12:30")[1] is False
print("OK")
'''

def test_assistant():
    with tempfile.TemporaryDirectory() as d:
        env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY") and not k.startswith("AI_PROVIDER")}
        env["AI_STRATEGY"] = "failover"   # this test checks the fallback order; test_ai_spread.py covers the default spread mode
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=d, capture_output=True, text=True, env=env, timeout=200)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-3000:]
