from getpass import getpass
from database import SessionLocal
from models import User
from auth import hash_password


def main():
    username = "patient_test"

    password = getpass("Enter new patient password (hidden): ")
    confirm = getpass("Confirm new password (hidden): ")

    if len(password) < 12:
        print("ERROR: Password must be at least 12 characters.")
        return

    if password != confirm:
        print("ERROR: Passwords do not match.")
        return

    db = SessionLocal()

    try:
        user = db.query(User).filter(
            User.username == username,
            User.role == "patient"
        ).first()

        if user is None:
            print("ERROR: Patient account not found.")
            return

        user.password = hash_password(password)
        db.commit()

        print("\nPatient password reset successfully.")
        print("Username:", user.username)
        print("User ID:", user.id)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
