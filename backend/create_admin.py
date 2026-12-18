"""Create the first admin account (the only account that cannot be made from the web page)."""
import sys
from getpass import getpass

from auth import hash_password
from database import SessionLocal, engine
from models import Base, User


def main():
    username = sys.argv[1] if len(sys.argv) > 1 else "admin"
    password = getpass(f"Password for admin '{username}' (12+ characters): ")
    if len(password) < 12:
        print("ERROR: password must have at least 12 characters.")
        return
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).filter(User.username == username).first():
            print("That username already exists.")
            return
        u = User(username=username, password=hash_password(password), role="admin")
        db.add(u); db.commit(); db.refresh(u)
        print(f"Admin created. id={u.id} username={u.username}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
