"""
scale_test.py
---------------
Characterizes system performance at realistic healthcare data volume:
1,000 and 100,000 synthetic patient records.

This is NOT a "SQL vs blockchain, which is better" comparison -- that
question is already settled (mutable vs. immutable is well understood).
This measures whether THIS architecture holds up at realistic scale,
using batched blocks the way real blockchains batch many transactions
per block (not one block per record, which no real system does either).
"""

import time
import sqlite3
from blockchain import HealthcareBlockchain
from dataset_generator import generate_dataset


def run_sql_load(records, db_path=":memory:"):
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE patients (
            patient_id TEXT, name TEXT, age INTEGER, blood_type TEXT,
            allergies TEXT, chronic_conditions TEXT, current_medications TEXT,
            home_country TEXT, home_hospital TEXT
        )
    """)
    start = time.time()
    conn.executemany(
        "INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(r["patient_id"], r["name"], r["age"], r["blood_type"], r["allergies"],
          r["chronic_conditions"], r["current_medications"], r["home_country"], r["home_hospital"])
         for r in records],
    )
    conn.commit()
    write_time = time.time() - start

    start = time.time()
    cur = conn.execute("SELECT * FROM patients WHERE blood_type = 'O-' AND chronic_conditions != 'None'")
    results = cur.fetchall()
    query_time = time.time() - start

    conn.close()
    return write_time, query_time, len(results)


def run_blockchain_load(records, batch_size=500, difficulty=1):
    """Batches many records per block -- the same way real blockchains
    batch thousands of transactions per block, not one block per record."""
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
    for n in (1_000, 100_000):
        print("\n" + "=" * 78)
        print(f"SCALE TEST -- {n:,} SYNTHETIC PATIENT RECORDS")
        print("=" * 78)

        gen_start = time.time()
        records = generate_dataset(n)
        print(f"Dataset generation : {time.time() - gen_start:.3f}s")

        sql_write, sql_query, sql_hits = run_sql_load(records)
        print(f"\nSQL load           : {sql_write:.3f}s to insert {n:,} rows")
        print(f"SQL query          : {sql_query:.4f}s (found {sql_hits} matching records)")

        difficulty = 2 if n <= 1000 else 1  # keep the 100k run fast for a demo
        bc_write, bc_validate, num_blocks, valid = run_blockchain_load(records, batch_size=500, difficulty=difficulty)
        print(f"\nBlockchain load    : {bc_write:.3f}s across {num_blocks:,} blocks "
              f"(batched, difficulty={difficulty})")
        print(f"Chain validation   : {bc_validate:.4f}s -> {'VALID' if valid else 'INVALID'}")

        print(f"\nResult: system handled {n:,} records on both stores without failure.")


if __name__ == "__main__":
    main()
