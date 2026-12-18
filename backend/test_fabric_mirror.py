"""fabric_mirror without a network: a stub `peer` script stands in for the real binary."""
import json, os, stat, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
CODE = r'''
import os, sys, json
sys.path.insert(0, sys.argv[1]); tmp = os.getcwd()
os.environ["HEALTHCARE_SECRET_KEY"] = "k" * 40
stub = os.path.join(tmp, "peer"); log = os.path.join(tmp, "calls.log")
open(stub, "w").write('#!/bin/sh\necho "$@" >> %s\nif [ -f %s ]; then echo "Error: boom" >&2; exit 1; fi\necho "Chaincode invoke successful. result: status:200 payload:\\"{}\\"" >&2\n' % (log, os.path.join(tmp, "fail")))
os.chmod(stub, 0o755)
import fabric_mirror, ledger_bridge
# disabled by default: nothing is sent
ledger_bridge.record_event("CONSENT_GRANTED", patient_id=1, doctor_id=2)
assert not os.path.exists(log) and ledger_bridge.status()["fabric"]["enabled"] is False
# enabled: sent to the (stub) peer with the right function and only ids
os.environ.update({"FABRIC_MIRROR": "1", "FABRIC_PEER_BIN": stub, "FABRIC_ORDERER_ADDR": "o:7050", "FABRIC_ORDERER_CA": "/x/ca.crt",
                   "FABRIC_PEER_A_ADDR": "p:7051", "FABRIC_PEER_A_TLS_CA": "/x/a-tls.crt",
                   "FABRIC_PEER_B_ADDR": "p:8051", "FABRIC_PEER_B_TLS_CA": "/x/b-tls.crt",
                   "FABRIC_MSP_ID": "HospitalAMSP", "FABRIC_MSP_DIR": "/x/msp"})
ledger_bridge.record_event("ACCESS_DENIED", patient_id=1, doctor_id=2, reason="no valid consent")
assert fabric_mirror.wait_idle(30)
line = open(log).read()
assert "RecordEvent" in line and "ACCESS_DENIED" in line and "healthchannel" in line and "--waitForEvent" in line, line
assert "p:7051" in line and "p:8051" in line, line
assert "/x/a-tls.crt" in line and "/x/b-tls.crt" in line, line
st = ledger_bridge.status(); assert st["fabric"]["sent"] == 1 and st["fabric"]["failed"] == 0 and st["valid"]
# a failing network never breaks the API call; it is counted
open(os.path.join(tmp, "fail"), "w").write("1")
h = ledger_bridge.record_event("CONSENT_REVOKED", patient_id=1, doctor_id=2, commitment_version=1, consent_commitment="a" * 64)
assert h, "local ledger append must still work"
assert fabric_mirror.wait_idle(60)
assert ledger_bridge.status()["fabric"]["failed"] == 1
print("OK")
'''
def test_fabric_mirror_stub():
    with tempfile.TemporaryDirectory() as tmp:
        clean_env = os.environ.copy()
        clean_env.pop("FABRIC_MIRROR", None)
        clean_env.pop("HARDHAT_MIRROR", None)
        p = subprocess.run([sys.executable, "-c", CODE, HERE], cwd=tmp, capture_output=True, text=True, timeout=200, env=clean_env)
        assert "OK" in p.stdout, p.stdout[-1500:] + p.stderr[-2500:]
