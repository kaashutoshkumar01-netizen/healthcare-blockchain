"""
tests/test_suite.py
----------------------
Automated tests with real assertions -- not "run it and read the
printout." Covers every core mechanism claimed elsewhere in this project.

Run with:  pytest tests/test_suite.py -v
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from blockchain import HealthcareBlockchain
from security import generate_patient_key, encrypt_record, decrypt_record
from cbcp import ConsentRecord, CrossBorderBridge
from offchain_store import OffChainStore
from consent_manager import ConsentManager, AccessDenied
from emergency_access import EmergencyAccess, EmergencyAccessLog, CRITICAL_FIELDS
from federated import local_train, federated_average


# ---------------------------------------------------------------------------
# blockchain.py
# ---------------------------------------------------------------------------
class TestBlockchain:
    def test_genesis_block_exists(self):
        chain = HealthcareBlockchain(difficulty=1)
        assert len(chain.chain) == 1
        assert chain.chain[0].index == 0

    def test_add_record_extends_chain(self):
        chain = HealthcareBlockchain(difficulty=1)
        chain.add_patient_record({"patient_id": "P1", "data": "test"})
        assert len(chain.chain) == 2

    def test_valid_chain_reports_valid(self):
        chain = HealthcareBlockchain(difficulty=1)
        chain.add_patient_record({"patient_id": "P1", "data": "a"})
        chain.add_patient_record({"patient_id": "P1", "data": "b"})
        valid, _ = chain.is_chain_valid()
        assert valid is True

    def test_tampering_is_detected(self):
        chain = HealthcareBlockchain(difficulty=1)
        chain.add_patient_record({"patient_id": "P1", "data": "original"})
        chain.chain[1].patient_record["data"] = "tampered"  # bypass mining
        valid, msg = chain.is_chain_valid()
        assert valid is False
        assert "tampered" in msg.lower()

    def test_hash_changes_when_content_changes(self):
        chain = HealthcareBlockchain(difficulty=1)
        block = chain.add_patient_record({"patient_id": "P1", "data": "x"})
        original_hash = block.hash
        block.patient_record["data"] = "y"
        assert block.calculate_hash() != original_hash


# ---------------------------------------------------------------------------
# security.py
# ---------------------------------------------------------------------------
class TestSecurity:
    def test_encrypt_decrypt_round_trip(self):
        key = generate_patient_key()
        plaintext = "Diagnosis: test condition"
        encrypted = encrypt_record(key, plaintext)
        assert encrypted != plaintext.encode()
        decrypted = decrypt_record(key, encrypted)
        assert decrypted == plaintext

    def test_wrong_key_cannot_decrypt(self):
        key1 = generate_patient_key()
        key2 = generate_patient_key()
        encrypted = encrypt_record(key1, "secret")
        with pytest.raises(Exception):
            decrypt_record(key2, encrypted)


# ---------------------------------------------------------------------------
# cbcp.py -- Cross-Border Consent Protocol
# ---------------------------------------------------------------------------
class TestCBCP:
    def test_approved_hospital_gets_access(self):
        key = generate_patient_key()
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        encrypted = encrypt_record(key, "test record")
        result = bridge.request_access("HospitalA", consent, encrypted, consent.version)
        assert result == "test record"

    def test_unapproved_hospital_denied(self):
        key = generate_patient_key()
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        encrypted = encrypt_record(key, "test record")
        result = bridge.request_access("HospitalB", consent, encrypted, consent.version)
        assert result is None

    def test_revocation_increments_version(self):
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        v_before = consent.version
        consent.revoke_all()
        assert consent.version == v_before + 1
        assert "HospitalA" not in consent.approved_hospitals

    def test_revoked_hospital_loses_access(self):
        key = generate_patient_key()
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        encrypted = encrypt_record(key, "test record")
        consent.revoke_all()
        result = bridge.request_access("HospitalA", consent, encrypted, consent.version)
        assert result is None

    def test_every_access_attempt_is_logged(self):
        key = generate_patient_key()
        consent = ConsentRecord(approved_hospitals=["HospitalA"])
        bridge = CrossBorderBridge(key)
        encrypted = encrypt_record(key, "x")
        bridge.request_access("HospitalA", consent, encrypted, consent.version)
        bridge.request_access("HospitalB", consent, encrypted, consent.version)
        actions = [entry["action"] for entry in consent.log]
        assert "GRANT" in actions
        assert "DENY" in actions


# ---------------------------------------------------------------------------
# offchain_store.py
# ---------------------------------------------------------------------------
class TestOffChainStore:
    def test_store_and_retrieve(self):
        store = OffChainStore()
        cid = store.store("large imaging payload")
        assert store.retrieve(cid) == "large imaging payload"

    def test_verify_passes_when_untampered(self):
        store = OffChainStore()
        cid = store.store("original data")
        assert store.verify(cid) is True

    def test_verify_fails_after_tampering(self):
        store = OffChainStore()
        cid = store.store("original data")
        store.tamper(cid, "tampered data")
        assert store.verify(cid) is False

    def test_retrieve_unknown_cid_raises(self):
        store = OffChainStore()
        with pytest.raises(KeyError):
            store.retrieve("cid_doesnotexist")


# ---------------------------------------------------------------------------
# consent_manager.py -- tiered consent
# ---------------------------------------------------------------------------
class TestConsentManager:
    def test_checkin_grants_basic_tier_only(self):
        cm = ConsentManager("P1")
        cm.check_in("HospitalX")
        result = cm.request_access("HospitalX", tier="basic", purpose="ROUTINE_CHECKUP")
        assert result["tier"] == "basic"

    def test_checkin_does_not_grant_full_tier(self):
        cm = ConsentManager("P1")
        cm.check_in("HospitalX")
        with pytest.raises(AccessDenied):
            cm.request_access("HospitalX", tier="full", purpose="SPECIALIST_REFERRAL")

    def test_explicit_grant_enables_full_tier(self):
        cm = ConsentManager("P1")
        cm.grant_full_history("HospitalX")
        result = cm.request_access("HospitalX", tier="full", purpose="SPECIALIST_REFERRAL")
        assert result["tier"] == "full"

    def test_invalid_purpose_rejected(self):
        cm = ConsentManager("P1")
        cm.check_in("HospitalX")
        with pytest.raises(ValueError):
            cm.request_access("HospitalX", tier="basic", purpose="NOT_A_REAL_PURPOSE")

    def test_only_patient_can_view_audit_log(self):
        cm = ConsentManager("P1")
        cm.check_in("HospitalX")
        with pytest.raises(AccessDenied):
            cm.get_audit_log_for_patient(requester_identity="hospital_admin")
        log = cm.get_audit_log_for_patient(requester_identity="P1")
        assert len(log) >= 1

    def test_revoke_removes_both_tiers(self):
        cm = ConsentManager("P1")
        cm.check_in("HospitalX")
        cm.grant_full_history("HospitalX")
        cm.revoke("HospitalX")
        assert "HospitalX" not in cm.basic_auto_share_hospitals
        assert "HospitalX" not in cm.full_history_approved_hospitals


# ---------------------------------------------------------------------------
# emergency_access.py -- break-glass
# ---------------------------------------------------------------------------
class TestEmergencyAccess:
    def test_break_glass_returns_only_critical_fields(self):
        log = EmergencyAccessLog()
        emergency = EmergencyAccess(log)
        full_record = {
            "patient_id": "P1", "name": "Test Patient", "blood_type": "O-",
            "allergies": "Penicillin", "chronic_conditions": "Diabetes",
            "current_medications": "Metformin", "full_history": "5 years of private notes",
        }
        critical, _ = emergency.request_break_glass(
            "dr_x", "emergency_physician", "HospitalX", full_record,
            justification="Unconscious patient, road accident",
        )
        assert set(critical.keys()) == set(CRITICAL_FIELDS)
        assert "full_history" not in critical
        assert "name" not in critical

    def test_unauthorized_role_rejected(self):
        log = EmergencyAccessLog()
        emergency = EmergencyAccess(log)
        with pytest.raises(PermissionError):
            emergency.request_break_glass(
                "admin_x", "hospital_admin", "HospitalX", {"patient_id": "P1"},
                justification="Trying to misuse break-glass",
            )

    def test_missing_justification_rejected(self):
        log = EmergencyAccessLog()
        emergency = EmergencyAccess(log)
        with pytest.raises(ValueError):
            emergency.request_break_glass(
                "dr_x", "doctor", "HospitalX", {"patient_id": "P1"}, justification="short",
            )

    def test_event_is_flagged_pending_review(self):
        log = EmergencyAccessLog()
        emergency = EmergencyAccess(log)
        _, entry_id = emergency.request_break_glass(
            "dr_x", "doctor", "HospitalX", {"patient_id": "P1"},
            justification="Unconscious patient needs treatment",
        )
        pending = log.pending_review()
        assert any(e["entry_id"] == entry_id for e in pending)

    def test_review_removes_from_pending(self):
        log = EmergencyAccessLog()
        emergency = EmergencyAccess(log)
        _, entry_id = emergency.request_break_glass(
            "dr_x", "doctor", "HospitalX", {"patient_id": "P1"},
            justification="Unconscious patient needs treatment",
        )
        log.mark_reviewed(entry_id, reviewer="P1", decision="JUSTIFIED")
        pending = log.pending_review()
        assert not any(e["entry_id"] == entry_id for e in pending)


# ---------------------------------------------------------------------------
# federated.py
# ---------------------------------------------------------------------------
class TestFederated:
    def test_local_train_returns_four_weights(self):
        weights = local_train("HospitalA", local_data_size=100, seed=1)
        assert len(weights) == 4

    def test_federated_average_is_actual_mean(self):
        w1 = [1.0, 2.0, 3.0, 4.0]
        w2 = [3.0, 4.0, 5.0, 6.0]
        avg = federated_average([w1, w2])
        assert avg == [2.0, 3.0, 4.0, 5.0]

    def test_more_local_data_means_less_noise(self):
        # Larger local_data_size -> smaller noise_scale -> weights closer to base
        small_data = local_train("H1", local_data_size=1, seed=42)
        large_data = local_train("H1", local_data_size=100000, seed=42)
        base = [0.42, -0.17, 0.63, 0.05]
        small_dev = sum(abs(a - b) for a, b in zip(small_data, base))
        large_dev = sum(abs(a - b) for a, b in zip(large_data, base))
        assert large_dev <= small_dev


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
