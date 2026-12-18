import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))


def run_script():
    with tempfile.TemporaryDirectory() as tmp:
        p = subprocess.run([sys.executable, os.path.join(HERE, "tests_review_fixes_script.py"), HERE],
                           cwd=tmp, capture_output=True, text=True, timeout=120)
        line = [l for l in p.stdout.splitlines() if l.startswith("RESULT=")]
        assert line, p.stdout + p.stderr
        return json.loads(line[0][7:])


def test_api_flow_and_ledger():
    r = run_script()
    assert r["no_consent"] == 403
    assert r["grant_without_status_field"] == 200
    assert r["allowed"] == 200
    assert r["other_patient_cannot_grant"] == 403
    assert r["revoke"] == 200 and r["after_revoke"] == 403
    assert r["emergency_not_enabled"] == 403          # was a 500 crash before (missing table)
    assert r["emergency_enabled"] == 200
    assert r["ledger"]["valid"] and r["ledger"]["pending_events"] == 0
    for t in ("CONSENT_GRANTED", "ACCESS_GRANTED", "ACCESS_DENIED", "CONSENT_REVOKED", "EMERGENCY_DENIED", "EMERGENCY_APPROVED"):
        assert t in r["event_types"], t
    assert r["no_personal_data_on_chain"]
    assert r["tamper_refused_on_reload"]


def test_tx_ids_do_not_repeat_after_restart(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sys.path.insert(0, HERE)
    import importlib, sql_database, hospital_node
    importlib.reload(sql_database); importlib.reload(hospital_node)
    a = hospital_node.HospitalNode("N1"); t1, _ = a.submit_transaction("dr", "doctor", "CREATE_RECORD", "P1", {"x": 1})
    b = hospital_node.HospitalNode("N1"); t2, _ = b.submit_transaction("dr", "doctor", "CREATE_RECORD", "P2", {"x": 2})
    assert t1 != t2


def test_main_has_no_demo_side_effects():
    src = open(os.path.join(HERE, "main.py")).read()
    assert "run_demo" not in src and "simulate_consent_check" not in src
