from getpass import getpass

from database import SessionLocal, engine
from models import Base, User
from auth import hash_password


def main():
    username = "doctor_test"

    password = getpass("Enter doctor password (hidden): ")

    if len(password) < 12:
        print("ERROR: Password must contain at least 12 characters.")
        return

    Base.metadata.create_all(bind=engine)  # works even before the API was started once
    db = SessionLocal()

    try:
        existing = (
            db.query(User)
            .filter(User.username == username)
            .first()
        )

        if existing:
            if existing.role == "doctor":
                print("Doctor account already exists.")
                print("Doctor ID:", existing.id)
            else:
                print("ERROR: Username belongs to a non-doctor account.")
            return

        doctor = User(
            username=username,
            password=hash_password(password),
            role="doctor"
        )

        db.add(doctor)
        db.commit()
        db.refresh(doctor)

        print("\nDoctor account created successfully.")
        print("Doctor ID:", doctor.id)
        print("Username:", doctor.username)
        print("Role:", doctor.role)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
