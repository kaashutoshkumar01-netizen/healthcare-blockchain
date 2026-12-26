"""N-hospital topology helper: legacy default unchanged, N-org mode driven by env only (no network needed)."""
import importlib
import fabric_topology as ft


def _reload(monkeypatch, **env):
    for k in ("FABRIC_NORGS", "FABRIC_NORDERERS", "FABRIC_POLICY_K", "FABRIC_WORK", "FABRIC_MULTIORG_WORK"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return importlib.reload(ft)


def test_legacy_default_is_two_orgs_one_orderer(monkeypatch):
    m = _reload(monkeypatch)
    assert m.counts() == (2, 1, 2)
    legacy = {"Hospital A": {"x": 1}, "Hospital B": {"x": 2}}
    assert m.build_orgs(legacy) is legacy


def test_five_orgs_three_orderers(monkeypatch, tmp_path):
    m = _reload(monkeypatch, FABRIC_NORGS="5", FABRIC_NORDERERS="3", FABRIC_WORK=str(tmp_path))
    assert m.counts() == (5, 3, 3)
    orgs = m.build_orgs({})
    assert list(orgs) == [f"Hospital {c}" for c in "ABCDE"]
    assert orgs["Hospital C"]["msp"] == "HospitalCMSP"
    assert orgs["Hospital C"]["address"] == "127.0.0.1:9051"
    assert len({o["chaincode_port"] for o in orgs.values()}) == 5
    assert len(m.orderers()) == 3


def test_limits_and_policy_k(monkeypatch, tmp_path):
    m = _reload(monkeypatch, FABRIC_NORGS="99", FABRIC_NORDERERS="99", FABRIC_POLICY_K="99", FABRIC_WORK=str(tmp_path))
    n, o, k = m.counts()
    assert n == 8 and o == 7 and k == 8
