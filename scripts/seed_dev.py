"""Development bootstrap script for seeding RBAC roles and an initial Super Admin."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from app.db.session import SessionLocal
from app.services.bootstrap import (
    ensure_initial_super_admin,
    seed_roles_and_permissions,
)


def main() -> None:
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL")
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD")
    full_name = os.getenv("BOOTSTRAP_ADMIN_NAME", "SmartAttend Super Admin")

    with SessionLocal() as db:
        seed_roles_and_permissions(db)
        print("Seeded RBAC roles and permissions.")
        if email and password:
            user = ensure_initial_super_admin(
                db, email=email, full_name=full_name, password=password
            )
            print(f"Ensured Super Admin: {user.email} (id={user.id})")
        else:
            print(
                "Skipped Super Admin creation; set BOOTSTRAP_ADMIN_EMAIL and "
                "BOOTSTRAP_ADMIN_PASSWORD to create one."
            )


if __name__ == "__main__":
    main()
