"""
evaluate.py
-------------
Formal evaluation: every metric below is computed from repeated trials
(mean, standard deviation, min, max) -- not a single anecdotal run, which
is what every other demo script in this project reports.

Run with:  python3 evaluate.py
"""

import statistics
import time
import io
from contextlib import redirect_stdout

from blockchain import HealthcareBlockchain
from security import generate_patient_key, encrypt_record, decrypt_record
from cbcp import ConsentRecord, CrossBorderBridge
from offchain_store import OffChainStore

TRIALS = 30


def stats(values):
    return {
        "mean": statistics.mean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
        "min": min(values),
        "max": max(values),
    }


def fmt(s, unit="s"):
    return f"mean={s['mean']*1000:.3f}ms  stdev={s['stdev']*1000:.3f}ms  min={s['min']*1000:.3f}ms  max={s['max']*1000:.3f}ms"


def eval_block_mining(difficulty):
    times = []
    for _ in range(TRIALS):
        chain = HealthcareBlockchain(difficulty=difficulty)
        start = time.perf_counter()
        chain.add_patient_record({"patient_id": "P1", "data": "sample record"})
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_encryption():
    key = generate_patient_key()
    payload = "Diagnosis: sample condition. Prescribed: sample medication." * 3
    times = []
    for _ in range(TRIALS):
        start = time.perf_counter()
        encrypt_record(key, payload)
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_decryption():
    key = generate_patient_key()
    payload = "Diagnosis: sample condition. Prescribed: sample medication." * 3
    encrypted = encrypt_record(key, payload)
    times = []
    for _ in range(TRIALS):
        start = time.perf_counter()
        decrypt_record(key, encrypted)
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_cbcp_access_grant():
    key = generate_patient_key()
    encrypted = encrypt_record(key, "sample record")
    times = []
    for _ in range(TRIALS):
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        start = time.perf_counter()
        with redirect_stdout(io.StringIO()):
            bridge.request_access("HospitalA", consent, encrypted, consent.version)
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_cbcp_access_deny():
    key = generate_patient_key()
    encrypted = encrypt_record(key, "sample record")
    times = []
    for _ in range(TRIALS):
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        start = time.perf_counter()
        with redirect_stdout(io.StringIO()):
            bridge.request_access("HospitalB", consent, encrypted, consent.version)
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_revocation():
    times = []
    for _ in range(TRIALS):
        consent = ConsentRecord(approved_hospitals=["HospitalA", "HospitalB", "HospitalC"])
        start = time.perf_counter()
        consent.revoke_all()
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_offchain_store(payload_size_kb):
    payload = "x" * (payload_size_kb * 1024)
    times = []
    for _ in range(TRIALS):
        store = OffChainStore()
        start = time.perf_counter()
        store.store(payload)
        times.append(time.perf_counter() - start)
    return stats(times)


def eval_tamper_detection_accuracy():
    """Not timing -- correctness rate across repeated random tamper attempts."""
    caught = 0
    for i in range(TRIALS):
        chain = HealthcareBlockchain(difficulty=1)
        chain.add_patient_record({"patient_id": "P1", "data": f"record_{i}"})
        chain.add_patient_record({"patient_id": "P1", "data": f"record_{i}_v2"})
        chain.chain[1].patient_record["data"] = "TAMPERED"
        valid, _ = chain.is_chain_valid()
        if not valid:
            caught += 1
    return caught, TRIALS


def main():
    print("=" * 78)
    print(f"FORMAL EVALUATION — {TRIALS} trials per metric, mean/stdev/min/max reported")
    print("=" * 78)

    print(f"\n[Blockchain] Block mining, difficulty=1:")
    print(f"  {fmt(eval_block_mining(1))}")
    print(f"[Blockchain] Block mining, difficulty=2:")
    print(f"  {fmt(eval_block_mining(2))}")

    print(f"\n[Security] Fernet encryption:")
    print(f"  {fmt(eval_encryption())}")
    print(f"[Security] Fernet decryption:")
    print(f"  {fmt(eval_decryption())}")

    print(f"\n[CBCP] Access grant (approved hospital):")
    print(f"  {fmt(eval_cbcp_access_grant())}")
    print(f"[CBCP] Access deny (unapproved hospital):")
    print(f"  {fmt(eval_cbcp_access_deny())}")
    print(f"[CBCP] Consent revocation:")
    print(f"  {fmt(eval_revocation())}")

    print(f"\n[Off-chain store] Store 10KB payload:")
    print(f"  {fmt(eval_offchain_store(10))}")
    print(f"[Off-chain store] Store 100KB payload:")
    print(f"  {fmt(eval_offchain_store(100))}")

    caught, total = eval_tamper_detection_accuracy()
    print(f"\n[Blockchain] Tamper detection accuracy: {caught}/{total} "
          f"({100*caught/total:.1f}%) tamper attempts correctly caught")

    print("\n" + "=" * 78)
    print("These are the numbers to cite in a Results section --")
    print("not single-run print statements from the demo scripts.")
    print("=" * 78)


if __name__ == "__main__":
    main()
