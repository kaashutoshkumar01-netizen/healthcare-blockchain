"""
run_node_simulation.py
------------------------
Simulates ONE hospital node continuously processing transactions from
different staff roles. Every transaction fills both the blockchain ledger
and the SQL table. Then we test:

  1. ACCESS       — can an unauthorized role perform an action? (should be blocked)
  2. SECURITY     — is a rogue direct database edit caught?
  3. ACCOUNTABILITY — can we prove, after the fact, exactly who did what?

Run with:  python3 run_node_simulation.py
"""

import json
from hospital_node import HospitalNode, AccessDenied
from sql_database import get_connection


def print_header(title):
    print("\n" + "=" * 74)
    print(title)
    print("=" * 74)


def run():
    node = HospitalNode("Hospital-Node-1")

    print_header("STEP 1 — CONTINUOUS TRANSACTIONS COMING INTO THE NODE")

    # A realistic stream of mixed staff actions, arriving one after another.
    stream = [
        ("dr_mehta", "doctor", "CREATE_RECORD", "P001", "Admitted: chest pain, ECG ordered"),
        ("nurse_rao", "nurse", "RECORD_VITALS", "P001", "BP 130/85, HR 92"),
        ("dr_mehta", "doctor", "ISSUE_PRESCRIPTION", "P001", "Aspirin 75mg, Atorvastatin 20mg"),
        ("nurse_rao", "nurse", "RECORD_VITALS", "P001", "BP 122/80, HR 78"),
        ("dr_mehta", "doctor", "UPDATE_RECORD", "P001", "Discharged: stable, follow-up in 2 weeks"),
    ]

    for user, role, action, patient_id, data in stream:
        tx_id, block = node.submit_transaction(user, role, action, patient_id, data)
        print(f"{tx_id} accepted -> block #{block.index} | hash {block.hash[:16]}...")

    print_header("STEP 2 — ACCESS CONTROL: WHO CAN ACTUALLY REACH THE DATA")

    # Legitimate read: a nurse checking on the patient
    print("\nNurse reading the record (allowed):")
    node.access_data("nurse_rao", "nurse", "P001")
    print("  -> access granted, read logged.")

    # Illegitimate write: hospital admin trying to alter a medical record
    print("\nAdmin attempting to CREATE a medical record (should be denied):")
    try:
        node.submit_transaction("admin_singh", "admin", "CREATE_RECORD", "P001", "Fake entry")
    except AccessDenied as e:
        print(f"  -> blocked: {e}")

    # External hospital access controlled by patient consent
    print("\n1. External hospital attempting to read WITHOUT patient consent:")
    try:
        node.access_data("clinic_x", "external_hospital", "P001", action="READ_RECORD")
        print("  -> ERROR: access was unexpectedly granted.")
    except AccessDenied as e:
        print(f"  -> correctly blocked: {e}")

    print("\n2. Patient grants consent to clinic_x:")
    node.consent_registry.grant("P001", "clinic_x")
    try:
        node.access_data("clinic_x", "external_hospital", "P001", action="READ_RECORD")
        print("  -> access granted after patient consent.")
    except AccessDenied as e:
        print(f"  -> ERROR: access denied despite consent: {e}")

    print("\n3. Patient revokes consent from clinic_x:")
    node.consent_registry.revoke("P001", "clinic_x")
    try:
        node.access_data("clinic_x", "external_hospital", "P001", action="READ_RECORD")
        print("  -> ERROR: access remained available after revocation.")
    except AccessDenied as e:
        print(f"  -> correctly blocked after revocation: {e}")

    print_header("STEP 3 — SECURITY: DETECTING A ROGUE DIRECT DATABASE EDIT")

    # Someone with raw database access (bypassing the node entirely) edits
    # a row directly in SQL — the way a rogue insider or a SQL injection
    # attack would, and the way NO application-level access control can stop.
    conn = get_connection()
    first_block = node.ledger.chain[1]
    target_row_id = first_block.patient_record["sql_row_id"]
    row = conn.execute("SELECT id, data FROM patients WHERE id = ?", (target_row_id,)).fetchone()
    row_id, raw = row
    payload = json.loads(raw)
    print(f"\nOriginal SQL row {row_id}: {payload['data']}")
    payload["data"] = "Admitted: minor headache, sent home"  # quietly rewrites history
    conn.execute("UPDATE patients SET data = ? WHERE id = ?", (json.dumps(payload), row_id))
    conn.commit()
    conn.close()
    print(f"Rogue edit applied directly to SQL row {row_id} (no application involved).")

    print("\nRunning integrity check (blockchain ledger vs current SQL content)...")
    valid, msg, mismatches = node.verify_integrity()
    print(f"Blockchain internal check: {msg}")
    if mismatches:
        for m in mismatches:
            print(f"  MISMATCH DETECTED -> {m['tx_id']} (SQL row {m['sql_row_id']}) no longer matches its recorded hash.")
    else:
        print("  No mismatches found.")

    print_header("STEP 4 — ACCOUNTABILITY: THE FULL LOG OF WHO DID WHAT")
    node.print_audit_log()

    print_header("SUMMARY — TAMPER DETECTION AND ACCOUNTABILITY")

    if mismatches:
        print(f"PASS: SQL tampering detected ({len(mismatches)} mismatch(es)).")
    else:
        print("FAIL: No SQL mismatches detected; tamper detection was NOT demonstrated.")

    print(
        "Blockchain internal integrity:",
        "PASS" if valid else "FAIL",
        "-",
        msg,
    )

    print(
        "Note: This simulation's audit log is in memory. "
        "It is not a permanent, immutable audit service."
    )


if __name__ == "__main__":
    run()
