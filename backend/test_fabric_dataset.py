"""Kaggle synthetic dataset rows travel between hospitals on a REAL Fabric network and arrive unchanged.

Run (network up):  FABRIC_ALL_PAIRS=1 FABRIC_WORK=<dir> FABRIC_NORGS=N FABRIC_NORDERERS=3 pytest backend/test_fabric_dataset.py -s
Only the file store is replaced by memory; Fabric, consent, audit, key wrapping and hashing are real.
Each tested row goes through every ordered hospital pair; the bytes received must equal the dataset row. A non-approved hospital is DENIED.
"""
import json
import os
import random
import uuid
import pytest

pytestmark = pytest.mark.skipif(os.environ.get("FABRIC_ALL_PAIRS") != "1", reason="needs a running Fabric network (FABRIC_ALL_PAIRS=1)")


@pytest.fixture()
def mem_store(monkeypatch, tmp_path):
    import storage_backends as sb
    blobs = {}

    def put(data, name="record.bin", backend=None):
        ptr = "minio://test/%d" % len(blobs); blobs[ptr] = bytes(data); return ptr, "minio"

    monkeypatch.setattr(sb, "put", put)
    monkeypatch.setattr(sb, "get", lambda ptr: blobs[ptr])
    # fresh store per test: pointers into this test's in-memory blobs never leak into the next run
    monkeypatch.setenv("FABRIC_STORE_FILE", str(tmp_path / "fabric_store.json"))


def test_dataset_rows_between_all_hospitals(mem_store):
    import fabric_client as fc
    from routers import fabric_dataset as ds
    letters = sorted(fc._orgs_all())
    assert len(ds.rows()) > 50000
    # random rows by default: a persistent chain never sees the same patient/record twice, so reruns pass
    default = ",".join(str(random.randrange(1000, 50000)) for _ in range(2))
    rows = [int(r) for r in os.environ.get("DATASET_ROWS", default).split(",")]
    ok = bad = 0
    for row in rows:
        for a in letters:
            for b in letters:
                if a == b:
                    continue
                r = ds.transfer_row(row, a, b)
                assert r["fabric_authorization"] == "GRANTED" and r["audit_verified"] and r["integrity"] == "SHA256-VERIFIED", r
                assert r["data_matches_row"] and r["success"], r
                assert json.loads(ds.row_json(row))["Name"] == r["received_preview"]["Name"]
                ok += 1
    print("dataset transfers verified:", ok)


def test_dataset_denied_without_consent(mem_store):
    import fabric_client as fc
    import fabric_storage_flow as flow
    from routers import fabric_dataset as ds
    letters = sorted(fc._orgs_all())
    row = 999
    pid = "DSPDENY" + uuid.uuid4().hex[:10]
    fc.register_patient(pid, json.dumps(["Hospital" + letters[0]]), letters[0])
    flow.upload(pid, "DENY-R", "r.txt", ds.row_json(row), "minio", True, letters[0])
    got = flow.retrieve(pid, "DENY-R", letters[1])
    assert got["fabric_authorization"] == "DENIED" and not got["success"]
