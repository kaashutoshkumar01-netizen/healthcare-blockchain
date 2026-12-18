"""
Healthcare blockchain with optional SQLite persistence.

Default mode remains in-memory for compatibility with existing tests
and research demos. Persistent mode stores blocks in SQLite.
"""

import hashlib
import json
import sqlite3
import time


class Block:
    def __init__(
        self,
        index,
        timestamp,
        patient_record,
        previous_hash,
        nonce=0,
        block_hash=None,
    ):
        self.index = index
        self.timestamp = timestamp
        self.patient_record = patient_record
        self.previous_hash = previous_hash
        self.nonce = nonce
        self.hash = (
            block_hash if block_hash is not None else self.calculate_hash()
        )

    def calculate_hash(self):
        block_string = json.dumps(
            {
                "index": self.index,
                "timestamp": self.timestamp,
                "patient_record": self.patient_record,
                "previous_hash": self.previous_hash,
                "nonce": self.nonce,
            },
            sort_keys=True,
        ).encode()

        return hashlib.sha256(block_string).hexdigest()

    def mine(self, difficulty=2):
        target = "0" * difficulty

        while not self.hash.startswith(target):
            self.nonce += 1
            self.hash = self.calculate_hash()


class HealthcareBlockchain:
    def __init__(self, difficulty=2, db_path=None):
        self.difficulty = difficulty
        self.db_path = db_path
        self.chain = []

        if self.db_path is None:
            self.chain = [self._create_genesis_block()]
        else:
            self._load_or_initialize_chain()

    def _create_genesis_block(self):
        genesis = Block(
            0,
            time.time(),
            {"info": "Genesis Block - Hospital Network Root"},
            "0",
        )
        genesis.mine(self.difficulty)
        return genesis

    def _connect(self):
        return sqlite3.connect(self.db_path)

    def _save_block(self, block):
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO blockchain_blocks
                    (
                        block_index,
                        timestamp,
                        patient_record,
                        previous_hash,
                        nonce,
                        block_hash
                    )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    block.index,
                    block.timestamp,
                    json.dumps(block.patient_record, sort_keys=True),
                    block.previous_hash,
                    block.nonce,
                    block.hash,
                ),
            )

    def _load_or_initialize_chain(self):
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    block_index,
                    timestamp,
                    patient_record,
                    previous_hash,
                    nonce,
                    block_hash
                FROM blockchain_blocks
                ORDER BY block_index
                """
            ).fetchall()

        if not rows:
            genesis = self._create_genesis_block()
            self.chain = [genesis]
            self._save_block(genesis)
            return

        self.chain = [
            Block(
                index=row[0],
                timestamp=row[1],
                patient_record=json.loads(row[2]),
                previous_hash=row[3],
                nonce=row[4],
                block_hash=row[5],
            )
            for row in rows
        ]

        valid, message = self.is_chain_valid()

        if not valid:
            raise ValueError(
                f"Stored blockchain failed integrity verification: {message}"
            )

        if self.chain[0].index != 0:
            raise ValueError("Stored blockchain is missing its genesis block.")

        if self.chain[0].previous_hash != "0":
            raise ValueError("Stored genesis block has an invalid previous hash.")

        for expected_index, block in enumerate(self.chain):
            if block.index != expected_index:
                raise ValueError(
                    "Stored blockchain has missing or out-of-order block indexes."
                )

        if not self.chain[0].patient_record.get("info", "").startswith("Genesis Block"):
            raise ValueError("Stored genesis block record is invalid.")

    def get_latest_block(self):
        return self.chain[-1]

    def add_patient_record(self, patient_record):
        new_block = Block(
            index=len(self.chain),
            timestamp=time.time(),
            patient_record=patient_record,
            previous_hash=self.get_latest_block().hash,
        )

        new_block.mine(self.difficulty)

        if self.db_path is not None:
            self._save_block(new_block)

        self.chain.append(new_block)
        return new_block

    def is_chain_valid(self):
        if not self.chain:
            return False, "Blockchain is empty."

        for i, current in enumerate(self.chain):
            if current.hash != current.calculate_hash():
                return False, f"Block {current.index} data has been tampered with."

            if i == 0:
                if current.previous_hash != "0":
                    return False, "Genesis block has an invalid previous hash."
            else:
                previous = self.chain[i - 1]

                if current.previous_hash != previous.hash:
                    return (
                        False,
                        f"Block {current.index} is broken from block {previous.index}.",
                    )

                if current.index != previous.index + 1:
                    return False, "Blockchain block indexes are not consecutive."

            if not current.hash.startswith("0" * self.difficulty):
                return False, f"Block {current.index} does not meet mining difficulty."

        return True, "Blockchain is intact. No tampering detected."

    def get_patient_history(self, patient_id):
        return [
            block.patient_record
            for block in self.chain
            if block.patient_record.get("patient_id") == patient_id
        ]

    def print_chain(self):
        for block in self.chain:
            print(
                f"Block {block.index} | Hash: {block.hash[:16]}... "
                f"| Prev: {block.previous_hash[:16]}..."
            )
            print(f"  Record: {block.patient_record}")
