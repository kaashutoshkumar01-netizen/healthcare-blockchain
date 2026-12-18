"""
hospital_node.py
------------------
Models ONE hospital node that continuously produces transactions
(admissions, prescriptions, vitals, record updates, reads).

Every transaction:
  1. Is checked against role-based access control (RBAC) first.
  2. Is written to the SQL table (fast, operational, day-to-day store).
  3. Is appended to the blockchain ledger (accountability + tamper-evidence),
     tagged with WHO performed it and a hash of the data at that moment.

This is what lets us answer, later, three questions with actual evidence
instead of theory:
  - Security:      was the data protected?
  - Accountability: who did what, and can we prove it?
  - Access:         who was allowed to see or change what?
"""

import time
import json
from blockchain import HealthcareBlockchain
from sql_database import init_db, insert_patient, get_connection
from security import sha256_hash


# ---- Role-Based Access Control (RBAC) -------------------------------------
# Defines exactly who is allowed to do what. This table is the single
# source of truth for access decisions in this simulation.
ROLE_PERMISSIONS = {
    "doctor": {"CREATE_RECORD", "UPDATE_RECORD", "READ_RECORD", "ISSUE_PRESCRIPTION"},
    "nurse": {"READ_RECORD", "RECORD_VITALS"},
    "admin": {"READ_RECORD", "MANAGE_USERS"},          # deliberately CANNOT create/edit medical records
    "external_hospital": {"READ_RECORD"},              # only reachable if patient has approved (see bridge demo)
    "patient": {"READ_OWN_RECORD"},
}


class AccessDenied(Exception):
    pass

class ConsentRegistry:
    """Persistent consent registry backed by SQLite."""

    def grant(self, patient_id, hospital):
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO patient_consents (patient_id, hospital, status)
                VALUES (?, ?, 'GRANTED')
                ON CONFLICT(patient_id, hospital)
                DO UPDATE SET
                    status = 'GRANTED',
                    updated_at = CURRENT_TIMESTAMP
                """,
                (patient_id, hospital),
            )
            conn.commit()
        finally:
            conn.close()

    def revoke(self, patient_id, hospital):
        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO patient_consents (patient_id, hospital, status)
                VALUES (?, ?, 'REVOKED')
                ON CONFLICT(patient_id, hospital)
                DO UPDATE SET
                    status = 'REVOKED',
                    updated_at = CURRENT_TIMESTAMP
                """,
                (patient_id, hospital),
            )
            conn.commit()
        finally:
            conn.close()

    def is_approved(self, patient_id, hospital):
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT status
                FROM patient_consents
                WHERE patient_id = ? AND hospital = ?
                """,
                (patient_id, hospital),
            ).fetchone()
            return row is not None and row[0] == "GRANTED"
        finally:
            conn.close()

class HospitalNode:
    def __init__(self, node_name="Hospital-Node-1"):
        init_db()
        self.node_name = node_name
        self.ledger = HealthcareBlockchain(difficulty=2,db_path="hospital_sim.db")
        self.audit_log = []   # accountability trail: who did what, when, outcome
        # continue numbering after a restart instead of reusing TX0001
        self.tx_counter = max(
            [int(b.patient_record['tx_id'][2:]) for b in self.ledger.chain[1:]
             if str(b.patient_record.get('tx_id', '')).startswith('TX')] or [0]
        )
        self.consent_registry = ConsentRegistry()

    def _check_access(self, role, action):
        allowed = ROLE_PERMISSIONS.get(role, set())
        if action not in allowed:
            raise AccessDenied(f"Role '{role}' is not authorized to perform '{action}'.")

    def _log(self, user, role, action, outcome, tx_id=None, block_hash=None,
             patient_id=None):
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())

        entry = {
            "tx_id": tx_id,
            "time": timestamp,
            "user": user,
            "role": role,
            "action": action,
            "outcome": outcome,
            "block_hash": block_hash[:12] if block_hash else None,
        }
        self.audit_log.append(entry)

        conn = get_connection()
        try:
            conn.execute(
                """
                INSERT INTO access_audit
                    (patient_id, user, role, action, outcome, reason)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    str(patient_id) if patient_id is not None else "UNKNOWN",
                    user,
                    role,
                    action,
                    outcome,
                    outcome,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def submit_transaction(self, user, role, action, patient_id, data):
        """A write operation: admit, prescribe, update, record vitals, etc."""
        try:
            self._check_access(role, action)
        except AccessDenied as e:
            self._log(user, role, action, f"DENIED - {e}",patient_id=patient_id)
            raise

        self.tx_counter += 1
        tx_id = f"TX{self.tx_counter:04d}"

        # 1. SQL — the operational record, fast to write and query
        insert_patient(patient_id, self.node_name, "Country A", {"tx_id": tx_id, "action": action, "data": data})
        conn = get_connection()
        row_id = conn.execute(
            "SELECT id FROM patients WHERE patient_id = ? ORDER BY id DESC LIMIT 1", (patient_id,)
        ).fetchone()[0]
        conn.close()

        # 2. Blockchain — the accountability + tamper-evidence layer
        record = {
            "tx_id": tx_id,
            "patient_id": patient_id,
            "action": action,
            "performed_by": user,
            "role": role,
            "sql_row_id": row_id,
            "data_hash": sha256_hash(str(data)),
        }
        block = self.ledger.add_patient_record(record)

        self._log(user, role, action, "APPROVED", tx_id, block.hash,patient_id=patient_id)
        return tx_id, block

    def access_data(self, user, role, patient_id, action="READ_RECORD"):
        """A read operation. Reads are also transactions — logged and
        access-controlled, not a free pass just because nothing was changed."""
        try:
            self._check_access(role, action)
        except AccessDenied as e:
            self._log(user, role, action, f"DENIED - {e}",patient_id=patient_id)
            raise
        if role == "external_hospital":
            if not self.consent_registry.is_approved(patient_id, user):
                message = (
                    f"Patient consent is required for external hospital '{user}'."
                )
                self._log(user, role, action, f"DENIED - {message}",patient_id=patient_id)
                raise AccessDenied(message)

        history = [b.patient_record for b in self.ledger.chain if b.patient_record.get("patient_id") == patient_id]
        self._log(user, role, action, f"APPROVED - returned {len(history)} record(s)",patient_id=patient_id)
        return history

    def verify_integrity(self):
        """Compare blockchain-recorded data hashes against current SQL rows."""
        mismatches = []
        conn = get_connection()
        try:
            for block in self.ledger.chain[1:]:
                rec = block.patient_record
                row_id = rec.get("sql_row_id")
                row = conn.execute(
                    "SELECT data FROM patients WHERE id = ?", (row_id,)
                ).fetchone()

                if row is None:
                    mismatches.append({
                        "tx_id": rec.get("tx_id"),
                        "sql_row_id": row_id,
                        "reason": "SQL row is missing",
                    })
                    continue

                try:
                    current_data = json.loads(row[0])["data"]
                    current_hash = sha256_hash(str(current_data))
                except (ValueError, KeyError, TypeError):
                    mismatches.append({
                        "tx_id": rec.get("tx_id"),
                        "sql_row_id": row_id,
                        "reason": "SQL data is malformed",
                    })
                    continue

                if current_hash != rec.get("data_hash"):
                    mismatches.append({
                        "tx_id": rec.get("tx_id"),
                        "sql_row_id": row_id,
                        "reason": "SQL data hash differs from blockchain",
                    })
        finally:
            conn.close()

        chain_valid, chain_msg = self.ledger.is_chain_valid()
        return chain_valid, chain_msg, mismatches

    def print_audit_log(self):
        print(f"\n--- Accountability Log: {self.node_name} ---")
        for entry in self.audit_log:
            tx = entry["tx_id"] or "-"
            bh = entry["block_hash"] or "-"
            print(f"[{entry['time']}] {tx:8} | {entry['user']:10} ({entry['role']:9}) | {entry['action']:16} | {entry['outcome']}")
