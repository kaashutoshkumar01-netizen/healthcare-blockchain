"""Drives the real HTTP API: consent flow, then waits until the events reached Fabric."""
import sys, time, httpx
B = sys.argv[1]; PW = "Passw0rd-long-1"
c = httpx.Client(base_url=B, timeout=60)
def login(u, p=PW):
    return {"Authorization": "Bearer " + c.post("/auth/login", data={"username": u, "password": p}).json()["access_token"]}
A = login("boss")
did = c.post("/admin/users", json={"username": "drfabric", "password": PW, "role": "doctor"}, headers=A).json()["id"]
c.post("/auth/register", json={"username": "patfabric", "password": PW, "role": "patient"})
P, D = login("patfabric"), login("drfabric")
pid = c.post("/patients", json={"name": "Asha", "age": 34, "gender": "Female", "phone": "9999"}, headers=P).json()["patient_id"]
assert c.get(f"/doctor/patient/{pid}", headers=D).status_code == 403
assert c.post("/grant-consent", json={"patient_id": pid, "doctor_id": did}, headers=P).status_code == 200
assert c.get(f"/doctor/patient/{pid}", headers=D).status_code == 200
assert c.post("/revoke-consent", json={"patient_id": pid, "doctor_id": did}, headers=P).status_code == 200
assert c.get(f"/doctor/patient/{pid}", headers=D).status_code == 403
print("api flow ok; waiting for Fabric ...")
for _ in range(120):
    st = c.get("/ledger/status").json()
    f = st["fabric"]
    if f["queued"] == 0 and f["sent"] + f["failed"] >= st["blocks"] - 1:   # every block except genesis
        break
    time.sleep(1)
print("ledger status:", st)
assert st["valid"] and f["failed"] == 0 and f["sent"] == st["blocks"] - 1 >= 6, st
