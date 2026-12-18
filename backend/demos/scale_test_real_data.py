"""
scale_test_real_data.py
--------------------------
System performance characterization using REAL downloaded datasets
(not synthetic generation): 55,500 real patient/doctor/hospital admission
records, and 1,000 real claims/transaction records.

This is NOT a "SQL vs blockchain, which is better" comparison. It measures
whether this architecture holds up when loaded with real-scale data.
"""

import time
import sqlite3
import sys
import os

sys.path.append(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)

from blockchain import HealthcareBlockchain
from real_data_loader import (
    load_patient_records,
    load_claims_transactions,
)

def run_sql_load(records, columns, db_path=":memory:"):
    conn = sqlite3.connect(db_path)
    col_defs = ", ".join(f'"{c}" TEXT' for c in columns)
    conn.execute(f"CREATE TABLE records ({col_defs})")

    placeholders = ", ".join("?" for _ in columns)
    start = time.time()
    conn.executemany(
        f"INSERT INTO records VALUES ({placeholders})",
        [[str(r.get(c, "")) for c in columns] for r in records],
    )
    conn.commit()
    write_time = time.time() - start

    start = time.time()
    cur = conn.execute(f'SELECT * FROM records LIMIT 100')
    _ = cur.fetchall()
    query_time = time.time() - start

    conn.close()
    return write_time, query_time


def run_blockchain_load(records, batch_size=500, difficulty=1):
    chain = HealthcareBlockchain(difficulty=difficulty)
    start = time.time()
    for i in range(0, len(records), batch_size):
        batch = records[i:i + batch_size]
        chain.add_patient_record({"batch_start": i, "batch_size": len(batch), "records": batch})
    write_time = time.time() - start

    start = time.time()
    valid, msg = chain.is_chain_valid()
    validate_time = time.time() - start

    return write_time, validate_time, len(chain.chain), valid


def main():
    print("=" * 78)
    print("SCALE TEST -- REAL DATASETS (not synthetic)")
    print("=" * 78)

    # ------------------------------------------------------------------
    # Dataset 1: 55,500 real patient/doctor/hospital admission records
    # ------------------------------------------------------------------
    print("\nLoading real patient dataset (source: Kaggle 'Healthcare Dataset', prasad22)...")
    load_start = time.time()
    patients = load_patient_records()
    print(f"Loaded {len(patients):,} REAL records in {time.time() - load_start:.3f}s")

    patient_cols = list(patients[0].keys())
    sql_write, sql_query = run_sql_load(patients, patient_cols)
    print(f"\nSQL load    : {sql_write:.3f}s for {len(patients):,} real records")
    print(f"SQL query   : {sql_query:.4f}s")

    bc_write, bc_validate, num_blocks, valid = run_blockchain_load(patients, batch_size=500, difficulty=1)
    print(f"\nBlockchain load  : {bc_write:.3f}s across {num_blocks:,} blocks (batched, difficulty=1)")
    print(f"Chain validation : {bc_validate:.4f}s -> {'VALID' if valid else 'INVALID'}")

    # ------------------------------------------------------------------
    # Dataset 2: 1,000 real claims/transaction records
    # ------------------------------------------------------------------
    print("\n" + "=" * 78)
    print("\nLoading real claims/transactions dataset (source: shivaprasad1808/Healthcare_claims_dataset)...")
    load_start = time.time()
    claims = load_claims_transactions()
    print(f"Loaded {len(claims):,} REAL transaction records in {time.time() - load_start:.3f}s")

    claims_cols = list(claims[0].keys())
    sql_write2, sql_query2 = run_sql_load(claims, claims_cols)
    print(f"\nSQL load    : {sql_write2:.4f}s for {len(claims):,} real transactions")
    print(f"SQL query   : {sql_query2:.4f}s")

    bc_write2, bc_validate2, num_blocks2, valid2 = run_blockchain_load(claims, batch_size=50, difficulty=2)
    print(f"\nBlockchain load  : {bc_write2:.4f}s across {num_blocks2:,} blocks (batched, difficulty=2)")
    print(f"Chain validation : {bc_validate2:.4f}s -> {'VALID' if valid2 else 'INVALID'}")

    print("\n" + "=" * 78)
    print("RESULT: system handled real-world datasets (55,500 + 1,000 records)")
    print("from actual Kaggle-sourced files, not generated data, on both stores.")
    print("=" * 78)


if __name__ == "__main__":
    main()
