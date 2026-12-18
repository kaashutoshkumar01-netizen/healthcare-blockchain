import csv
from pathlib import Path

import openpyxl
from sqlalchemy.dialects.sqlite import insert

from database import SessionLocal
from models import ResearchAdmission, ResearchClaim


BASE_DIR = Path(__file__).resolve().parent

PATIENTS_CSV = (
    BASE_DIR
    / "datasets"
    / "real_data"
    / "healthcare_patients_dataset.csv"
)

CLAIMS_XLSX = (
    BASE_DIR
    / "datasets"
    / "real_data"
    / "healthcare_claims_transactions.xlsx"
)

BATCH_SIZE = 500


def import_admissions(db):
    print("\nImporting admission records...")

    imported = 0

    with PATIENTS_CSV.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        reader = csv.DictReader(file)

        for row_number, row in enumerate(reader, start=1):
            record = {
                "source_row": row_number,
                "patient_name": row["Name"],
                "age": row["Age"],
                "gender": row["Gender"],
                "blood_type": row["Blood Type"],
                "medical_condition": row["Medical Condition"],
                "admission_date": row["Date of Admission"],
                "doctor": row["Doctor"],
                "hospital": row["Hospital"],
                "insurance_provider": row["Insurance Provider"],
                "billing_amount": row["Billing Amount"],
                "room_number": row["Room Number"],
                "admission_type": row["Admission Type"],
                "discharge_date": row["Discharge Date"],
                "medication": row["Medication"],
                "test_results": row["Test Results"],
            }

            statement = (
                insert(ResearchAdmission)
                .values(**record)
                .on_conflict_do_nothing(
                    index_elements=["source_row"]
                )
            )

            db.execute(statement)
            imported += 1

            if imported % BATCH_SIZE == 0:
                db.commit()
                print(f"Processed {imported:,} admission rows")

        db.commit()

    total = db.query(ResearchAdmission).count()

    print(f"Admission rows processed: {imported:,}")
    print(f"Admission rows in database: {total:,}")


def import_claims(db):
    print("\nImporting claims records...")

    workbook = openpyxl.load_workbook(
        CLAIMS_XLSX,
        read_only=True,
        data_only=True
    )

    processed = 0

    try:
        worksheet = workbook.active
        rows = worksheet.iter_rows(values_only=True)
        headers = next(rows)

        for row in rows:
            if not row or row[0] is None:
                continue

            record = dict(zip(headers, row))

            claim_id = str(record["Claim ID"]).strip()

            if not claim_id:
                continue

            service_date = record.get("Date of Service")

            if service_date is not None:
                service_date = str(service_date)

            values = {
                "claim_id": claim_id,
                "provider_id": str(record.get("Provider ID")),
                "source_patient_id": str(record.get("Patient ID")),
                "date_of_service": service_date,
                "billed_amount": str(record.get("Billed Amount")),
                "procedure_code": str(record.get("Procedure Code")),
                "diagnosis_code": str(record.get("Diagnosis Code")),
                "allowed_amount": str(record.get("Allowed Amount")),
                "paid_amount": str(record.get("Paid Amount")),
                "insurance_type": str(record.get("Insurance Type")),
                "claim_status": str(record.get("Claim Status")),
                "reason_code": str(record.get("Reason Code")),
                "follow_up_required": str(
                    record.get("Follow-up Required")
                ),
                "ar_status": str(record.get("AR Status")),
                "outcome": str(record.get("Outcome")),
            }

            statement = (
                insert(ResearchClaim)
                .values(**values)
                .on_conflict_do_nothing(
                    index_elements=["claim_id"]
                )
            )

            db.execute(statement)
            processed += 1

            if processed % BATCH_SIZE == 0:
                db.commit()
                print(f"Processed {processed:,} claim rows")

        db.commit()

    finally:
        workbook.close()

    total = db.query(ResearchClaim).count()

    print(f"Claim rows processed: {processed:,}")
    print(f"Claim rows in database: {total:,}")


def main():
    db = SessionLocal()

    try:
        import_admissions(db)
        import_claims(db)

        print("\n=== IMPORT SUMMARY ===")
        print(
            "Total admission records:",
            db.query(ResearchAdmission).count()
        )
        print(
            "Total claims records:",
            db.query(ResearchClaim).count()
        )

        print("\nImport completed successfully.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
