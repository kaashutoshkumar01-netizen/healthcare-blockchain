"""Every hospital can share a record with every other hospital (A->B, B->A, A->C ... E->D), on a REAL Fabric network.

Run (network from hyperledger-fabric/native-network-multiorg must be up):
  FABRIC_ALL_PAIRS=1 FABRIC_WORK=<work dir> FABRIC_NORGS=5 FABRIC_NORDERERS=3 pytest backend/test_fabric_all_pairs.py -s
Only the file store (IPFS/MinIO) is replaced by memory here; Fabric, consent, audit, key wrapping and hashing are real.
For each ordered pair (X, Y), X != Y: patient registered at X with every hospital approved -> X uploads (encrypted, key wrapped for
all hospitals, CID + SHA-256 on Fabric) -> Y requests access -> chaincode grants, audit entry exists, Y decrypts with ITS OWN key,
SHA-256 equals the hash on the ledger. A second patient approved for the home hospital only: Y is DENIED (and the denial is on the ledger).
"""
import os
import time
import pytest

pytestmark = pytest.mark.skipif(os.environ.get("FABRIC_ALL_PAIRS") != "1", reason="needs a running Fabric network (FABRIC_ALL_PAIRS=1)")


@pytest.fixture()
def mem_store(monkeypatch):
    import storage_backends as sb
    blobs = {}

    def put(data, name="record.bin", backend=None):
        ptr = "minio://test/%d" % len(blobs); blobs[ptr] = bytes(data); return ptr, "minio"

    monkeypatch.setattr(sb, "put", put)
    monkeypatch.setattr(sb, "get", lambda ptr: blobs[ptr])
    monkeypatch.setenv("FABRIC_STORE_FILE", "/tmp/fabric_store_pairs.json")
    return blobs


def test_every_hospital_to_every_other_hospital(mem_store):
    import fabric_client as fc
    import fabric_storage_flow as flow
    letters = list(fc._orgs_all())
    assert len(letters) >= 5, "start the network with NORGS>=5 and set FABRIC_NORGS"
    run = str(int(time.time()))[-6:]
    allh = ["Hospital" + x for x in letters]
    ok, failed = 0, []
    for x in letters:
        for y in letters:
            if x == y:
                continue
            pid, rid = "P%s%s%s" % (run, x, y), "R%s%s%s" % (run, x, y)
            body = ("record of patient %s from hospital %s for hospital %s" % (pid, x, y)).encode() * 20
            try:
                fc.register_patient(pid, __import__("json").dumps(allh), x)
                up = flow.upload(pid, rid, "rec.txt", body, "minio", True, x)
                assert up["success"] and len(up["key_wrapped_for"]) == len(letters)
                got = flow.retrieve(pid, rid, y)
                assert got["fabric_authorization"] == "GRANTED", got
                assert got["fabric_audit_verified"] is True, got
                assert got["success"] and got["integrity"] == "SHA256-VERIFIED" and got["data"] == body, got
                assert got["decrypted_with"].startswith("Hospital " + y), got
                ok += 1; print("PASS  Hospital %s -> Hospital %s" % (x, y))
            except Exception as e:                      # keep going so every pair is reported
                failed.append((x, y, str(e)[:200])); print("FAIL  Hospital %s -> Hospital %s : %s" % (x, y, str(e)[:200]))
    print("pairs shared and verified: %d of %d" % (ok, len(letters) * (len(letters) - 1)))
    assert not failed, failed


def test_no_consent_means_denied_for_every_other_hospital(mem_store):
    import fabric_client as fc
    import fabric_storage_flow as flow
    letters = list(fc._orgs_all())
    run = str(int(time.time()))[-6:]
    for x in letters:
        pid, rid = "D%s%s" % (run, x), "RD%s%s" % (run, x)
        fc.register_patient(pid, __import__("json").dumps(["Hospital" + x]), x)
        flow.upload(pid, rid, "rec.txt", b"private " * 10, "minio", True, x)
        for y in letters:
            if y == x:
                continue
            got = flow.retrieve(pid, rid, y)
            assert got["fabric_authorization"] == "DENIED" and not got["success"], (x, y, got)
    print("denied without consent: every hospital pair checked")
