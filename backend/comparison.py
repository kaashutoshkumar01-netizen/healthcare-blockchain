"""
comparison.py
--------------
Runs the same workload against both systems and shows where they differ:
  1. Write speed (blockchain's proof-of-work costs time; SQL doesn't have it)
  2. Tamper detection (blockchain catches it; SQL doesn't)
"""

import time
from blockchain import HealthcareBlockchain
from sql_database import (
    init_db,
    insert_patient,
    get_patient_history,
    tamper_record,
    reset_db,
    get_connection,
)


def benchmark_write_speed(n=20):
    # Blockchain
    bc = HealthcareBlockchain(difficulty=2)
    start = time.time()
    for i in range(n):
        bc.add_patient_record(
            {"patient_id": "P100", "hospital": "General Hospital", "country": "Country A", "data": f"visit_{i}"}
        )
    bc_time = time.time() - start

    # SQL
    reset_db()
    start = time.time()
    for i in range(n):
        insert_patient("P100", "General Hospital", "Country A", {"visit": i})
    sql_time = time.time() - start

    return bc_time, sql_time


def demonstrate_tamper_detection():
    print("\n--- Tamper Detection Test ---")

    # Blockchain side
    bc = HealthcareBlockchain(difficulty=2)
    bc.add_patient_record({"patient_id": "P200", "hospital": "City Hospital", "data": "Prescribed: Amoxicillin"})
    bc.add_patient_record({"patient_id": "P200", "hospital": "City Hospital", "data": "Follow-up: Normal"})

    valid, msg = bc.is_chain_valid()
    print(f"[Blockchain] Before tampering -> {msg}")

    # Simulate a bad actor silently editing block 1's data after the fact,
    # without redoing the proof-of-work (which is exactly what an attacker
    # would try to avoid, since redoing it for every later block is
    # deliberately expensive).
    bc.chain[1].patient_record["data"] = "Prescribed: Penicillin"
    valid, msg = bc.is_chain_valid()
    print(f"[Blockchain] After tampering  -> {msg}")

    # SQL side
    reset_db()
    insert_patient("P200", "City Hospital", "Country A", {"note": "Prescribed: Amoxicillin"})
    conn = get_connection()
    row_id = conn.execute("SELECT id FROM patients WHERE patient_id = 'P200'").fetchone()[0]
    conn.close()

    print(f"[SQL Database] Before tampering -> {get_patient_history('P200')}")
    tamper_record(row_id, {"note": "Prescribed: Penicillin"})
    print(f"[SQL Database] After tampering  -> {get_patient_history('P200')}")
    print("[SQL Database] No error, no warning — the change looks like it was always there.")


if __name__ == "__main__":
    init_db()
    bc_time, sql_time = benchmark_write_speed(20)
    print(f"Blockchain write time for 20 records: {bc_time:.4f}s")
    print(f"SQL write time for 20 records:        {sql_time:.4f}s")
    demonstrate_tamper_detection()
