"""
main.py
-------
Runs the full demo: a patient treated at a home hospital, then at an
abroad hospital, walking through every layer of the proposed
architecture — data source, patient consent, national blockchain,
cross-border bridge — then runs the blockchain-vs-SQL comparison.

Run with:  python3 main.py
"""

from blockchain import HealthcareBlockchain
from security import generate_patient_key, encrypt_record, decrypt_record, simulate_consent_check
from sql_database import init_db
import comparison


def print_header(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def run_demo():
    print_header("BLOCKCHAIN IN HEALTHCARE — SIMULATION")

    # Layer 2: Patient Identity & Consent
    patient_key = generate_patient_key()
    approved_hospitals = ["Home Hospital", "Abroad Hospital"]

    # Layer 1: Data Sources -> encrypted before it ever touches the chain
    raw_record_home = "Diagnosis: Cardiac arrhythmia. Prescribed: Beta blockers."
    encrypted_home = encrypt_record(patient_key, raw_record_home)

    # Layer 3: National Blockchain (Home Country)
    home_chain = HealthcareBlockchain(difficulty=2)
    home_chain.add_patient_record(
        {
            "patient_id": "P001",
            "hospital": "Home Hospital",
            "country": "Country A",
            "data": encrypted_home.decode(),  # ciphertext only, never plaintext
        }
    )
    print("Home country blockchain: record added (encrypted).")

    # Layer 4: Cross-Border Bridge
    requesting_hospital = "Abroad Hospital"
    if simulate_consent_check(requesting_hospital, approved_hospitals):
        print(f"Cross-border bridge: '{requesting_hospital}' is patient-approved. Access granted.")
        token = home_chain.chain[-1].patient_record["data"]
        decrypted = decrypt_record(patient_key, token)
        print(f'Abroad hospital can now read: "{decrypted}"')
    else:
        print(f"Cross-border bridge: '{requesting_hospital}' is NOT approved. Access denied.")

    # Layer 3: Abroad hospital's own national blockchain
    abroad_chain = HealthcareBlockchain(difficulty=2)
    abroad_chain.add_patient_record(
        {
            "patient_id": "P001",
            "hospital": "Abroad Hospital",
            "country": "Country B",
            "data": "Surgery performed. Recovery normal.",
        }
    )
    print("Abroad hospital blockchain: new record added on its own national ledger.")

    # Integrity check on both chains
    for name, chain in [("Home", home_chain), ("Abroad", abroad_chain)]:
        valid, msg = chain.is_chain_valid()
        print(f"{name} chain integrity check: {msg}")

    print_header("BLOCKCHAIN vs SQL — TAMPER DETECTION & PERFORMANCE")
    comparison.demonstrate_tamper_detection()
    bc_time, sql_time = comparison.benchmark_write_speed(20)
    print(f"\nWrite speed (20 records) -> Blockchain: {bc_time:.4f}s | SQL: {sql_time:.4f}s")

    print_header("SUMMARY")
    print("Blockchain: slower to write, but tampering is mathematically detectable.")
    print("SQL: much faster, but a tampered row is indistinguishable from a real one.")
    print("This is exactly why the proposed architecture uses SQL for fast, routine")
    print("hospital operations, and blockchain only for the tamper-proof, cross-border trail.")


if __name__ == "__main__":
    init_db()
    run_demo()
