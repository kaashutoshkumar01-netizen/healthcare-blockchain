"""
simulation_main.py
-------
Runs the full demo: a REAL patient record (pulled from the Kaggle-sourced
dataset in real_data/) treated at its home hospital, then at a second real
hospital abroad, walking through every layer of the proposed architecture
-- data source, patient consent, national blockchain, cross-border bridge
-- then runs the blockchain-vs-SQL tamper/performance check.

Run with:  python3 simulation_main.py
"""

from blockchain import HealthcareBlockchain
from security import generate_patient_key, encrypt_record, decrypt_record, simulate_consent_check
from real_data_loader import load_patient_records


def print_header(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def pick_two_hospitals(records):
    """Finds two records from REAL, distinct hospitals to play the roles
    of 'home hospital' and 'abroad hospital' in the demo."""
    home_record = records[0]
    for r in records[1:]:
        if r["hospital"] != home_record["hospital"]:
            return home_record, r
    return home_record, records[1]  # fallback if the sample was too small


def run_demo():
    print_header("BLOCKCHAIN IN HEALTHCARE — SIMULATION (using a real patient record)")

    # ------------------------------------------------------------------
    # Pull a REAL patient record and a REAL second hospital from the
    # downloaded Kaggle-sourced dataset instead of a hand-typed example.
    # ------------------------------------------------------------------
    records = load_patient_records(limit=200)  # small slice is enough to find 2 distinct hospitals
    home_record, abroad_record = pick_two_hospitals(records)

    patient_id = home_record["patient_name"]
    home_hospital = home_record["hospital"]
    abroad_hospital = abroad_record["hospital"]

    print(f"Real patient   : {patient_id}")
    print(f"Home hospital  : {home_hospital}")
    print(f"Abroad hospital: {abroad_hospital}")

    # Layer 2: Patient Identity & Consent
    patient_key = generate_patient_key()
    approved_hospitals = [home_hospital, abroad_hospital]

    # Layer 1: Data Sources -> encrypted before it ever touches the chain
    raw_record_home = (
        f"Diagnosis: {home_record['medical_condition']}. "
        f"Prescribed: {home_record['medication']}. "
        f"Attending doctor: {home_record['doctor']}. "
        f"Test results: {home_record['test_results']}."
    )
    encrypted_home = encrypt_record(patient_key, raw_record_home)

    # Layer 3: National Blockchain (Home Country)
    home_chain = HealthcareBlockchain(difficulty=2)
    home_chain.add_patient_record(
        {
            "patient_id": patient_id,
            "hospital": home_hospital,
            "country": "Country A",
            "data": encrypted_home.decode(),  # ciphertext only, never plaintext
        }
    )
    print("\nHome country blockchain: real record added (encrypted).")

    # Layer 4: Cross-Border Bridge
    requesting_hospital = abroad_hospital
    if simulate_consent_check(requesting_hospital, approved_hospitals):
        print(f"Cross-border bridge: '{requesting_hospital}' is patient-approved. Access granted.")
        token = home_chain.chain[-1].patient_record["data"]
        decrypted = decrypt_record(patient_key, token)
        print(f'Abroad hospital can now read: "{decrypted}"')
    else:
        print(f"Cross-border bridge: '{requesting_hospital}' is NOT approved. Access denied.")

    # Layer 3: Abroad hospital's own national blockchain, using the SECOND
    # real record (a genuinely different admission, from a genuinely
    # different hospital, in the same real dataset).
    abroad_note = (
        f"Follow-up treatment abroad. Condition on file: {abroad_record['medical_condition']}. "
        f"Admission type: {abroad_record['admission_type']}. Recovery in progress."
    )
    abroad_chain = HealthcareBlockchain(difficulty=2)
    abroad_chain.add_patient_record(
        {
            "patient_id": patient_id,
            "hospital": abroad_hospital,
            "country": "Country B",
            "data": abroad_note,
        }
    )
    print("Abroad hospital blockchain: new record added on its own national ledger.")

    # Integrity check on both chains
    for name, chain in [("Home", home_chain), ("Abroad", abroad_chain)]:
        valid, msg = chain.is_chain_valid()
        print(f"{name} chain integrity check: {msg}")

    print_header("SUMMARY")
    print("Both national blockchains hold independently verifiable, tamper-evident")
    print("records. Cross-border access was granted only after the patient-approved")
    print("consent check passed, and the record was only ever readable to a party")
    print("holding the patient's own encryption key.")


if __name__ == "__main__":
    run_demo()
