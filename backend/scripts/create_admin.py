from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.routers.auth import create_user
from app.core.helpers import audit


def main():
    name = input("Administrator full name: ").strip()
    try:
        email = TypeAdapter(EmailStr).validate_python(input("Email: ").strip())
    except ValidationError:
        raise SystemExit("Enter a valid email address.") from None
    password = getpass("Password (at least 12 characters): ")
    if password != getpass("Confirm password: ") or not 12 <= len(password) <= 128 or not 1 <= len(name) <= 120:
        raise SystemExit("Check the supplied name and password.")
    with SessionLocal() as db:
        try:
            user = create_user(db, "admin", name, email, password)
            audit(db, user, "admin_provisioned", user.username)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise SystemExit("An account with that email already exists.") from None
        print(f"Administrator username: {user.username}")


if __name__ == "__main__":
    main()
