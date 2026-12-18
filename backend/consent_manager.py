"""
consent_manager.py
---------------------
Tiered, purpose-aware consent -- the fix for the friction problem in the
original single-tier CBCP design.

Two tiers, so a routine hospital visit doesn't require a live consent
prompt, while sensitive full-history sharing stays patient-controlled:

  BASIC PROFILE   -- blood type, allergies, chronic conditions, current
                      medications. Auto-shared the moment a patient CHECKS
                      IN at a hospital (home or abroad). The act of
                      physically going to that hospital IS the signal of
                      intent -- no separate pop-up needed.

  FULL HISTORY    -- complete visit/treatment history. Requires an
                      earlier, EXPLICIT opt-in from the patient (e.g. added
                      before travel). This is the tier that stays strictly
                      patient-controlled.

Every access of either tier must declare a PURPOSE ("ROUTINE_CHECKUP",
"EMERGENCY_TREATMENT", "SPECIALIST_REFERRAL", "INSURANCE_AUDIT", ...).
That purpose is stored immutably next to who accessed what.

The full audit log (who accessed what, and why) can only be retrieved by
the patient themselves -- not by a hospital, not by an admin.
"""

import time
import hashlib


VALID_PURPOSES = {
    "ROUTINE_CHECKUP", "EMERGENCY_TREATMENT", "SPECIALIST_REFERRAL",
    "FOLLOW_UP_CARE", "INSURANCE_AUDIT", "RESEARCH_WITH_CONSENT",
}


class AccessDenied(Exception):
    pass


class ConsentManager:
    def __init__(self, patient_id):
        self.patient_id = patient_id
        self.version = 1
        self.basic_auto_share_hospitals = set()     # implicit, via check-in
        self.full_history_approved_hospitals = set()  # explicit opt-in only
        self.audit_log = []  # accountability trail -- who, what tier, what purpose, when

    # -----------------------------------------------------------------
    # Point 5: check-in IS the authorization for the basic tier.
    # No separate consent prompt -- arriving at the hospital is the signal.
    # -----------------------------------------------------------------
    def check_in(self, hospital):
        self.basic_auto_share_hospitals.add(hospital)
        self._log_event("CHECK_IN", hospital, tier="basic", purpose="ROUTINE_CHECKUP",
                         note="Implicit consent: patient physically checked in")

    # -----------------------------------------------------------------
    # Full history stays explicit opt-in, set up in advance by the patient
    # (e.g. before international travel), separate from check-in.
    # -----------------------------------------------------------------
    def grant_full_history(self, hospital):
        self.full_history_approved_hospitals.add(hospital)
        self.version += 1
        self._log_event("GRANT_FULL_HISTORY", hospital, tier="full", purpose="PATIENT_INITIATED",
                         note="Explicit patient opt-in for full history")

    def revoke(self, hospital):
        self.basic_auto_share_hospitals.discard(hospital)
        self.full_history_approved_hospitals.discard(hospital)
        self.version += 1
        self._log_event("REVOKE", hospital, tier="both", purpose="PATIENT_INITIATED",
                         note="Patient revoked all access")

    # -----------------------------------------------------------------
    # Point 3 & 6: every access must declare WHY, and it's logged.
    # -----------------------------------------------------------------
    def request_access(self, hospital, tier, purpose):
        if purpose not in VALID_PURPOSES:
            raise ValueError(f"'{purpose}' is not a recognized purpose. Must be one of {VALID_PURPOSES}")

        if tier == "basic":
            allowed = hospital in self.basic_auto_share_hospitals
        elif tier == "full":
            allowed = hospital in self.full_history_approved_hospitals
        else:
            raise ValueError("tier must be 'basic' or 'full'")

        outcome = "GRANTED" if allowed else "DENIED"
        self._log_event(f"ACCESS_{outcome}", hospital, tier=tier, purpose=purpose)

        if not allowed:
            raise AccessDenied(
                f"'{hospital}' is not authorized for '{tier}' tier access "
                f"(patient has not checked in / opted in there)."
            )
        return {"tier": tier, "purpose": purpose, "hospital": hospital, "version": self.version}

    def _log_event(self, action, hospital, tier, purpose, note=""):
        entry_id = hashlib.sha256(f"{self.patient_id}{action}{hospital}{time.time()}".encode()).hexdigest()[:10]
        self.audit_log.append({
            "entry_id": entry_id,
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "hospital": hospital,
            "tier": tier,
            "purpose": purpose,
            "note": note,
        })

    # -----------------------------------------------------------------
    # Point 6: ONLY the patient can view the full "who accessed what, why" log.
    # -----------------------------------------------------------------
    def get_audit_log_for_patient(self, requester_identity):
        if requester_identity != self.patient_id:
            raise AccessDenied(
                f"'{requester_identity}' is not authorized to view this audit log. "
                f"Only the patient themself can see who accessed their record and why."
            )
        return self.audit_log
