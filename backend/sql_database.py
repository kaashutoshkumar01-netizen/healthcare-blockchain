import sqlite3
import json
import os

DB_NAME = "hospital_sim.db"


def get_connection():
    return sqlite3.connect(DB_NAME)


def init_db():
    conn = get_connection()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT,
                hospital TEXT,
                country TEXT,
                data TEXT
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS patient_consents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT NOT NULL,
                hospital TEXT NOT NULL,
                status TEXT NOT NULL
                    CHECK (status IN ('GRANTED', 'REVOKED')),
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (patient_id, hospital)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS access_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT NOT NULL,
                user TEXT NOT NULL,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                outcome TEXT NOT NULL,
                reason TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS blockchain_blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                block_index INTEGER NOT NULL UNIQUE,
                timestamp REAL NOT NULL,
                patient_record TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                nonce INTEGER NOT NULL,
                block_hash TEXT NOT NULL
            )
        """)

        conn.commit()
    finally:
        conn.close()

def reset_db():
    if os.path.exists(DB_NAME):
        os.remove(DB_NAME)

    init_db()


def insert_patient(patient_id, hospital, country, data):
    conn = get_connection()

    conn.execute(
        """
        INSERT INTO patients
        (patient_id, hospital, country, data)
        VALUES (?, ?, ?, ?)
        """,
        (
            patient_id,
            hospital,
            country,
            json.dumps(data)
        )
    )

    conn.commit()
    conn.close()


def get_patient_history(patient_id):
    conn = get_connection()

    rows = conn.execute(
        """
        SELECT id, patient_id, hospital, country, data
        FROM patients
        WHERE patient_id = ?
        """,
        (patient_id,)
    ).fetchall()

    conn.close()

    results = []

    for row in rows:
        results.append(
            {
                "id": row[0],
                "patient_id": row[1],
                "hospital": row[2],
                "country": row[3],
                "data": json.loads(row[4])
            }
        )

    return results


def tamper_record(row_id, new_data):
    conn = get_connection()

    conn.execute(
        """
        UPDATE patients
        SET data = ?
        WHERE id = ?
        """,
        (
            json.dumps(new_data),
            row_id
        )
    )

    conn.commit()
    conn.close()
