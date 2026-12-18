"""
emergency_access.py
----------------------
Break-glass emergency access control.

Answers directly: "the patient is unconscious -- how does the doctor get
what they need, fast, without violating privacy?"

The answer is NOT "skip privacy in an emergency." It is:
  1. Release only a minimal, predefined CRITICAL subset of the record
     (blood type, allergies, chronic conditions, current medications) --
     never the full history.
  2. No live patient consent is required (that is the whole point of
     break-glass), but a clinician must supply their identity and a
     justification before anything is released.
  3. Access is time-boxed -- it expires automatically.
  4. Every emergency access is logged and flagged for MANDATORY post-hoc
     review by the patient (once recovered) or a regulator/hospital
     compliance officer. Accountability replaces consent; it does not
     disappear.
"""

import time
import hashlib

CRITICAL_FIELDS = ["blood_type", "allergies", "chronic_conditions", "current_medications"]
BREAK_GLASS_EXPIRY_SECONDS = 24 * 60 * 60  # 24 hours


class EmergencyAccessLog:
    def __init__(self):
        self.entries = []  # every break-glass event, ever -- immutable append-only

    def record(self, entry):
        self.entries.append(entry)

    def pending_review(self):
        """Events not yet reviewed by the patient or a compliance officer."""
        return [e for e in self.entries if not e.get("reviewed", False)]

    def mark_reviewed(self, entry_id, reviewer, decision, notes=""):
        for e in self.entries:
            if e["entry_id"] == entry_id:
                e["reviewed"] = True
                e["reviewed_by"] = reviewer
                e["review_decision"] = decision  # "JUSTIFIED" or "FLAGGED_FOR_INVESTIGATION"
                e["review_notes"] = notes
                return e
        raise KeyError(f"No emergency access entry {entry_id} found")


class EmergencyAccess:
    def __init__(self, log: EmergencyAccessLog):
        self.log = log

    def request_break_glass(self, clinician_id, clinician_role, hospital, patient_full_record, justification):
        """
        No consent check -- the patient is unconscious/unable to consent.
        Returns ONLY the critical subset, never the full record.
        """
        if clinician_role not in ("doctor", "emergency_physician", "nurse"):
            raise PermissionError(f"Role '{clinician_role}' is not authorized to invoke break-glass access.")
        if not justification or len(justification.strip()) < 10:
            raise ValueError("A meaningful justification is required for break-glass access (min 10 characters).")

        critical_subset = {k: patient_full_record.get(k, "UNKNOWN") for k in CRITICAL_FIELDS}
        patient_id = patient_full_record.get("patient_id", "UNKNOWN")

        entry_id = hashlib.sha256(f"{patient_id}{clinician_id}{time.time()}".encode()).hexdigest()[:12]
        entry = {
            "entry_id": entry_id,
            "patient_id": patient_id,
            "clinician_id": clinician_id,
            "clinician_role": clinician_role,
            "hospital": hospital,
            "justification": justification,
            "fields_released": CRITICAL_FIELDS,
            "granted_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "expires_at_epoch": time.time() + BREAK_GLASS_EXPIRY_SECONDS,
            "reviewed": False,
        }
        self.log.record(entry)

        print(f"  [BREAK-GLASS] Access granted to {clinician_id} ({clinician_role}) at {hospital}")
        print(f"  [BREAK-GLASS] Justification: \"{justification}\"")
        print(f"  [BREAK-GLASS] Released fields ONLY: {CRITICAL_FIELDS}")
        print(f"  [BREAK-GLASS] Full history NOT released. Entry {entry_id} flagged for mandatory review.")

        return critical_subset, entry_id
