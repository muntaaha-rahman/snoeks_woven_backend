"""Create an account, or reset its password (which also signs out all its devices).

    python -m app.create_user info@snoekswonen.nl
"""

import sys
from getpass import getpass

from app import auth, models
from app.database import Base, SessionLocal, engine


def set_password(db, email: str, password: str) -> bool:
    """Returns True if a new account was created."""
    email = email.strip().lower()
    user = db.query(models.User).filter_by(email=email).first()
    created = user is None
    if created:
        user = models.User(email=email)
        db.add(user)
    else:
        db.query(models.AuthSession).filter_by(user_id=user.id).delete()
    user.password_hash = auth.hash_password(password)
    db.commit()
    return created


def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Usage: python -m app.create_user <email>")
    password = getpass("Password: ")
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        sys.exit(f"Use at least {auth.MIN_PASSWORD_LENGTH} characters.")
    if getpass("Repeat password: ") != password:
        sys.exit("Passwords do not match.")

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        created = set_password(db, sys.argv[1], password)
    print("Account created." if created else "Password changed; signed-in devices were signed out.")


if __name__ == "__main__":
    main()
