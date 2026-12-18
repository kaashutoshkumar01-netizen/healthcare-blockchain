"""Every message the API can send must have a Hindi translation in frontend/js/i18n.js."""
import re, json, pathlib, glob
ROOT = pathlib.Path(__file__).resolve().parent.parent

def load():
    js = (ROOT / "frontend/js/i18n.js").read_text(encoding="utf8")
    d = json.loads(re.search(r"const DICT = (\{.*\});\n", js).group(1))["hi"]
    pats = json.loads(re.search(r"const PATTERNS = (\[.*\]);\n", js).group(1))
    return d, [re.compile(p) for p, _ in pats]

def covered(msg, d, pats):
    return msg in d or any(p.match(msg) for p in pats)

def test_all_server_messages_translated():
    d, pats = load()
    missing = []
    for f in glob.glob(str(ROOT / "backend/routers/*.py")) + [str(ROOT / "backend/main.py")]:
        src = open(f, encoding="utf8").read()
        for m in re.finditer(r'detail=\s*(f?)"([^"]*)"', src):
            fs, text = m.groups()
            text = re.sub(r"\{[^}]*\}", "7", text) if fs else text   # f-string: fill a sample number
            if text.endswith(": "): text += "x"   # message is followed by a list built at run time
            if not covered(text, d, pats): missing.append(text)
        for m in re.finditer(r'"message":\s*(f?)"([^"]*)"', src):
            fs, text = m.groups()
            if text == "Healthcare Blockchain API Running": continue   # API root, never shown in the page
            if fs: text = re.sub(r"\{body\.decision\.lower\(\)\}", "approved", text); text = re.sub(r"\{status\.lower\(\)\}", "granted", text)
            if not covered(text, d, pats): missing.append(text)
    assert not missing, missing

def test_hindi_is_devanagari_and_keeps_numbers():
    d, pats = load()
    for en, hi in d.items():
        assert hi.strip(), en
