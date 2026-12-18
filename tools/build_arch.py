"""Builds frontend/js/arch-data.js (the data behind architecture.html and architecture3d.html) from the real source files,
so the code snippets and line numbers are always the real ones. Run from the project root: python tools/build_arch.py"""
import json, re
LAYERS = ["Browser", "Gateway", "Routers (API)", "Core logic", "Data and ledger", "Research simulation"]
# id, layer, title, file, symbol regex, plain-language purpose
N = [
("ui_app", 0, "App (6 roles)", "frontend/js/app.js", r"^async function enter", "Sign in, role screens, appointments, consent, charts. Talks to the API with a short-lived token."),
("ui_web", 0, "3D website", "frontend/js/chain3d.js", r"^function start", "The welcome page: a 3D hash-chained ledger drawn with three.js, bundled, no CDN."),
("ui_charts", 0, "Charts", "frontend/js/charts.js", r"function bar\(", "Bar, donut/pie, line and histogram drawn as plain SVG."),
("gw_main", 1, "FastAPI main", "backend/main.py", r"^async def security_headers", "Security headers (CSP, no inline scripts), 1 MB body limit, HTTPS redirect, custom 404."),
("gw_rate", 1, "Rate limiter", "backend/ratelimit.py", r"^def check", "Locks a user+address after 5 failed logins; limits register, reset and contact too."),
("r_auth", 2, "Auth routes", "backend/routers/authentication.py", r"^def login", "Register, login, refresh, logout, change/reset password. Access token 15 min, refresh 8 h."),
("r_consent", 2, "Consent routes", "backend/routers/consent.py", r"^def grant_consent", "Patient grants or revokes access for one doctor, lab, pharmacy or insurer."),
("r_doctor", 2, "Doctor routes", "backend/routers/doctor.py", r"^def get_patient_for_doctor", "Doctor opens a patient record: allowed only with consent."),
("r_emerg", 2, "Emergency (break-glass)", "backend/routers/emergency.py", r"^def request_emergency_access", "Time-limited access with a written reason; the patient sees it afterwards."),
("r_serv", 2, "Lab, pharmacy, insurance, history", "backend/routers/services.py", r"^def add_lab_result", "Each action needs consent. Also 'who accessed my data' and 'download my data'."),
("r_appt", 2, "Appointments", "backend/routers/appointments.py", r"^def book", "Patient books a free 30-minute slot; doctor confirms, declines or completes."),
("r_admin", 2, "Admin and compliance", "backend/routers/admin.py", r"^def stats", "Accounts, counts, deletion requests, contact messages. Cannot read patient records."),
("r_data", 2, "Research and chart data", "backend/routers/charts.py", r"^def research_charts", "Counts and ranges over 55,500 admissions and 1,000 claims. No names."),
("c_access", 3, "Consent check", "backend/access.py", r"^def require_consent", "One function every staff action goes through. No consent: refuse and log it."),
("c_auth", 3, "Tokens and passwords", "backend/auth.py", r"^def create_access_token", "PyJWT tokens pinned to HS256; bcrypt password hashes."),
("c_mail", 3, "Mailer", "backend/mailer.py", r"^def send_notice", "Password reset and appointment notices. Logs only when no SMTP is set."),
("c_bridge", 3, "Ledger bridge", "backend/ledger_bridge.py", r"^def record_event", "Turns every consent, access, emergency and appointment event into a ledger block (ids only)."),
("d_sql", 4, "SQLite database", "backend/models.py", r"^class Appointment", "Users, patients, consents, labs, prescriptions, claims, appointments, tokens."),
("d_chain", 4, "Hash-chained ledger", "backend/blockchain.py", r"^    def is_chain_valid", "Blocks linked by SHA-256 hash pointers, proof of work (difficulty 2), validation."),
("d_fab", 4, "Fabric mirror (optional)", "backend/fabric_mirror.py", r"^def submit", "Copies each event to a real Hyperledger Fabric network. Off unless enabled."),
("s_node", 5, "Multi-node simulation", "backend/node_server.py", r"    def resolve_conflicts", "Several nodes, each with its own chain; longest valid chain wins."),
("s_hosp", 5, "Hospital node", "backend/hospital_node.py", r"    def _log", "Logs who did what with a data hash; compares chain hashes with the database."),
("s_cbcp", 5, "Cross-border consent (CBCP)", "backend/cbcp.py", r"^class ConsentRecord", "Consent version plus hash of approved hospitals; revoking bumps the version."),
]
E = [("ui_app","gw_main"),("ui_web","gw_main"),("ui_charts","ui_app"),("gw_main","gw_rate"),("gw_main","r_auth"),("gw_main","r_consent"),("gw_main","r_doctor"),("gw_main","r_emerg"),("gw_main","r_serv"),("gw_main","r_appt"),("gw_main","r_admin"),("gw_main","r_data"),
 ("r_auth","c_auth"),("r_auth","gw_rate"),("r_auth","c_mail"),("r_auth","d_sql"),("r_consent","d_sql"),("r_consent","c_bridge"),("r_doctor","c_access"),("r_emerg","c_bridge"),("r_emerg","d_sql"),("r_serv","c_access"),("r_serv","d_sql"),("r_appt","d_sql"),("r_appt","c_bridge"),("r_appt","c_mail"),("r_admin","d_sql"),("r_data","d_sql"),
 ("c_access","d_sql"),("c_access","c_bridge"),("c_bridge","d_chain"),("c_bridge","d_fab"),("d_chain","s_node"),("s_hosp","d_chain"),("s_hosp","s_cbcp"),("s_node","s_hosp")]
F = {
"Sign in": ["ui_app:Browser sends username and password","gw_main:Security checks and body limit","r_auth:Checks the password","gw_rate:5 wrong tries lock the account for 5 minutes","c_auth:Creates a 15-minute token","ui_app:Token kept for this tab only"],
"Grant consent": ["ui_app:Patient presses Grant","gw_main:Token checked","r_consent:Only the record's owner can change consent","d_sql:Consent row saved","c_bridge:Event CONSENT_GRANTED","d_chain:New block mined and linked"],
"Doctor opens a record": ["ui_app:Doctor enters a patient ID","r_doctor:Doctor route","c_access:Is there a current GRANTED consent?","c_bridge:ACCESS_GRANTED or ACCESS_DENIED is recorded","d_chain:Block added (ids only)","d_sql:Record returned only if allowed"],
"Emergency access": ["ui_app:Doctor writes the reason","r_emerg:Needs admin-enabled emergency permission","d_sql:Time-limited request stored","c_bridge:EMERGENCY event","d_chain:Block added","ui_app:Patient later sees reason and expiry in the history"],
"Book an appointment": ["ui_app:Patient picks doctor, date, free slot","r_appt:Checks slot, hours, limits, double booking","d_sql:Appointment saved (REQUESTED)","c_bridge:APPOINTMENT_REQUESTED (no reason text)","d_chain:Block added","c_mail:Email notice when the doctor decides"],
"Verify the ledger": ["ui_app:Ledger status panel","gw_main:/ledger/status","c_bridge:Loads the chain","d_chain:Re-hashes every block and link","ui_app:Shows Integrity VALID or the broken block"],
}
def find(path, rx):
    L = open(path, encoding="utf8").read().split("\n")
    for i, l in enumerate(L):
        if re.search(rx, l):
            end = min(len(L), i + 14)
            return i + 1, "\n".join(L[i:end])
    raise SystemExit("symbol not found: %s %s" % (path, rx))
nodes = []
for id_, layer, title, path, rx, why in N:
    ln, code = find(path, rx)
    nodes.append({"id": id_, "layer": layer, "title": title, "file": path.replace("backend/", "backend/").replace("frontend/", "frontend/"), "line": ln, "why": why, "code": code})
flows = {k: [dict(zip(("id", "step"), s.split(":", 1))) for s in v] for k, v in F.items()}
open("frontend/js/arch-data.js", "w", encoding="utf8").write("// Generated by tools/build_arch.py from the real source files. Do not edit.\nwindow.ARCH = " + json.dumps({"layers": LAYERS, "nodes": nodes, "edges": E, "flows": flows}, ensure_ascii=False) + ";\n")
print(len(nodes), "nodes", len(E), "edges", len(flows), "flows")
