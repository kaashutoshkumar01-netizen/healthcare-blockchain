"""
privacy_emergency_demo.py
----------------------------
Demonstrates the four conceptual fixes directly:

  3. Privacy mechanism      -- encryption + data minimization + purpose logging
  4. Unconscious patient    -- break-glass emergency access (critical data only)
  5. Cross-border friction  -- check-in IS the basic-tier authorization, no prompt
  6. Patient-only audit     -- only the patient can see who accessed what, and why

Run with:  python3 privacy_emergency_demo.py
"""
import sys
import os

sys.path.append(
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)
from security import generate_patient_key, encrypt_record, decrypt_record
from consent_manager import ConsentManager, AccessDenied
from emergency_access import EmergencyAccess, EmergencyAccessLog


def header(title):
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def run():
    header("SCENARIO SETUP")
    patient_id = "P-2001"
    patient_key = generate_patient_key()
    consent = ConsentManager(patient_id)

    full_patient_record = {
        "patient_id": patient_id,
        "name": "Anonymized Patient",
        "blood_type": "O-",
        "allergies": "Penicillin",
        "chronic_conditions": "Type 2 Diabetes",
        "current_medications": "Metformin",
        "full_history": "5 years of visit notes, lab results, imaging reports...",
    }
    print(f"Patient {patient_id} has a home hospital (Country A) and is about to travel abroad.")

    # ------------------------------------------------------------------
    # POINT 3: Privacy mechanism -- encrypt before anything touches a ledger
    # ------------------------------------------------------------------
    header("POINT 3 — HOW PRIVACY IS ACTUALLY PROVIDED")
    encrypted = encrypt_record(patient_key, full_patient_record["full_history"])
    print(f"Full history encrypted under the PATIENT's own key before ever being stored:")
    print(f"  Ciphertext (truncated): {encrypted[:40]}...")
    print("Even a full copy of the ledger reveals nothing without this key.")
    print("Access will ALSO be scoped by tier (basic vs full) and logged by purpose (below).")

    # ------------------------------------------------------------------
    # POINT 5: Cross-border, without re-asking for consent at treatment time
    # ------------------------------------------------------------------
    header("POINT 5 — ABROAD HOSPITAL: CHECK-IN IS THE AUTHORIZATION, NOT A NEW PROMPT")
    print("Patient physically checks in at 'Abroad Hospital' for treatment abroad...")
    consent.check_in("Abroad Hospital")
    print("  -> Basic profile is now available to 'Abroad Hospital'. No pop-up. No delay.")

    print("\n'Abroad Hospital' requests the BASIC profile for routine treatment:")
    result = consent.request_access("Abroad Hospital", tier="basic", purpose="ROUTINE_CHECKUP")
    print(f"  -> GRANTED: {result}")

    print("\n'Abroad Hospital' also tries to pull the FULL history (was never explicitly approved):")
    try:
        consent.request_access("Abroad Hospital", tier="full", purpose="SPECIALIST_REFERRAL")
    except AccessDenied as e:
        print(f"  -> DENIED (correctly): {e}")
    print("This is the actual privacy boundary: routine care flows immediately,")
    print("but deeper history still needs the patient's own earlier, explicit opt-in.")

    # ------------------------------------------------------------------
    # POINT 4: The unconscious-patient emergency scenario
    # ------------------------------------------------------------------
    header("POINT 4 — PATIENT ARRIVES UNCONSCIOUS AT A THIRD HOSPITAL (NO CONSENT POSSIBLE)")
    log = EmergencyAccessLog()
    emergency = EmergencyAccess(log)

    print("Patient is brought to 'City Emergency Center' unconscious after an accident.")
    print("They have NEVER checked in or granted consent there. A doctor invokes break-glass:\n")

    critical_data, entry_id = emergency.request_break_glass(
        clinician_id="dr_alvarez",
        clinician_role="emergency_physician",
        hospital="City Emergency Center",
        patient_full_record=full_patient_record,
        justification="Patient unconscious, road traffic accident, needs immediate treatment.",
    )
    print(f"\nDoctor receives ONLY: {critical_data}")
    print("Full history, name, and everything else stayed inaccessible.")

    # ------------------------------------------------------------------
    # POINT 6: Only the patient can see who accessed their record, and why
    # ------------------------------------------------------------------
    header("POINT 6 — PATIENT-ONLY VIEW: WHO ACCESSED MY RECORD, AND WHY?")
    print("A hospital administrator tries to view the access log directly:")
    try:
        consent.get_audit_log_for_patient(requester_identity="hospital_admin_002")
    except AccessDenied as e:
        print(f"  -> DENIED (correctly): {e}")

    print(f"\nThe patient ({patient_id}) views their own log:")
    my_log = consent.get_audit_log_for_patient(requester_identity=patient_id)
    for entry in my_log:
        print(f"  [{entry['time']}] {entry['action']:16} | {entry['hospital']:20} | "
              f"tier={entry['tier']:5} | purpose={entry['purpose']}")

    print(f"\nEmergency access is tracked SEPARATELY and flagged for the patient's post-hoc review:")
    for entry in log.pending_review():
        print(f"  [PENDING REVIEW] {entry['clinician_id']} at {entry['hospital']} "
              f"-- \"{entry['justification']}\" (entry {entry['entry_id']})")

    print("\nOnce recovered, the patient (or a compliance officer) reviews it:")
    log.mark_reviewed(entry_id, reviewer=patient_id, decision="JUSTIFIED",
                       notes="Confirmed accident, treatment was appropriate.")
    print(f"  -> Entry {entry_id} marked JUSTIFIED by {patient_id}. No longer pending.")

    header("SUMMARY")
    print("Privacy      : encryption + tiered scope (basic vs full), never all-or-nothing")
    print("Emergency    : break-glass releases ONLY critical fields, no consent needed, but")
    print("               mandatory logging + post-hoc review replaces live consent")
    print("Cross-border : check-in grants basic tier immediately -- no friction for routine care")
    print("Accountability: only the patient can see the full 'who accessed what, and why' log")


if __name__ == "__main__":
    run()
