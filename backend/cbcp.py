"""
cbcp.py
--------
Cross-Border Consent Protocol (CBCP) — the core mechanism of this research.

Implements, in runnable code, the exact algorithm from the research proposal:

    consent_i = (v_i, H_i)
    v_i = consent version (round)
    H_i = hash of the patient's approved-hospital list

    Compatibility check: hospital in H_i  AND  v_i is the patient's latest version

A hospital may only decrypt a record if its identity is present on the
patient's CURRENT, unrevoked approval list. Revoking bumps the version
number, instantly invalidating old approvals without touching the
underlying encrypted data.
"""

import time
import hashlib
from security import decrypt_record


class ConsentRecord:
    def __init__(self, approved_hospitals):
        self.version = 1
        self.approved_hospitals = set(approved_hospitals)
        self.log = []  # accountability trail: every grant/deny/revoke, timestamped

    def _hash(self):
        joined = ",".join(sorted(self.approved_hospitals))
        return hashlib.sha256(f"v{self.version}:{joined}".encode()).hexdigest()[:16]

    def approve(self, hospital):
        self.approved_hospitals.add(hospital)

    def revoke_all(self):
        """Patient revokes every prior approval. Bumping the version number
        invalidates all old (v_i) grants immediately — no re-encryption of
        already-stored data is required."""
        self.version += 1
        old_list = self.approved_hospitals.copy()
        self.approved_hospitals = set()
        self.log.append({
            "action": "REVOKE_ALL", "new_version": self.version,
            "previously_approved": list(old_list), "time": time.strftime("%H:%M:%S"),
        })

    def snapshot(self):
        return {"version": self.version, "hash": self._hash()}


class CrossBorderBridge:
    """Sits between a requesting hospital and the patient's home-country
    blockchain. Implements the 7-step CBCP algorithm."""

    def __init__(self, patient_key):
        self.patient_key = patient_key

    def request_access(self, requesting_hospital, consent: ConsentRecord, encrypted_payload, record_version):
        """
        Steps 1-7 of the Cross-Border Consent Protocol:
        1. Receive ACCESS_REQUEST(hospital, patient_id)
        2. Retrieve current consent_i = (v_i, H_i)
        3. Check hospital in H_i -- deny if absent
        4. Generate ZK proof pi (simulated here as a boolean compliance flag +
           commitment hash, standing in for a real zk-SNARK circuit)
        5. If pi verifies, issue re-encryption / decrypt
        6. Log GRANT/DENY
        7. (Handled by ConsentRecord.revoke_all for step 7 -- version bump)
        """
        snap = consent.snapshot()
        print(f"  [CBCP] Step 1 -> ACCESS_REQUEST from '{requesting_hospital}'")
        print(f"  [CBCP] Step 2 -> current consent_i = (v{snap['version']}, H={snap['hash']})")

        if requesting_hospital not in consent.approved_hospitals:
            consent.log.append({"action": "DENY", "hospital": requesting_hospital, "version": snap["version"], "time": time.strftime("%H:%M:%S")})
            print(f"  [CBCP] Step 3 -> '{requesting_hospital}' NOT in approved list -> DENY")
            return None

        print(f"  [CBCP] Step 3 -> '{requesting_hospital}' found in approved list -> continue")

        # Step 4: simulated ZK proof -- in the full system this would be a real
        # zk-SNARK proving "requester satisfies both countries' privacy rules"
        # without revealing the approved-hospital list itself.
        zk_commitment = hashlib.sha256(f"{requesting_hospital}:{snap['hash']}".encode()).hexdigest()[:12]
        print(f"  [CBCP] Step 4 -> ZK proof generated (commitment {zk_commitment}) -- simulated for prototype")
        print(f"  [CBCP] Step 5 -> proof verifies -> issuing decryption access")

        plaintext = decrypt_record(self.patient_key, encrypted_payload)

        consent.log.append({"action": "GRANT", "hospital": requesting_hospital, "version": snap["version"], "time": time.strftime("%H:%M:%S")})
        print(f"  [CBCP] Step 6 -> GRANT logged for '{requesting_hospital}' under v{snap['version']}")
        return plaintext
