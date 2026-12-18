from getpass import getpass
from database import SessionLocal
from models import User
from auth import hash_password


def main():
    username = "doctor_test"

    password = getpass("Enter new doctor password (hidden): ")
    confirm_password = getpass("Confirm new password (hidden): ")

    if len(password) < 12:
        print("ERROR: Password must be at least 12 characters.")
        return

    if password != confirm_password:
        print("ERROR: Passwords do not match.")
        return

    db = SessionLocal()

    try:
        doctor = db.query(User).filter(
            User.username == username
        ).first()

        if doctor is None:
            print("ERROR: Doctor account not found.")
            return

        if doctor.role != "doctor":
            print("ERROR: This account is not a doctor.")
            return

        doctor.password = hash_password(password)
        db.commit()

        print("\nDoctor password reset successfully.")
        print("Username:", doctor.username)
        print("Doctor ID:", doctor.id)
        print("Role:", doctor.role)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
