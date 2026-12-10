"""Command-line tools.

uv run python -m app.cli seed                       # cities, localities, settings
uv run python -m app.cli create-admin --email a@b.c --name "Asha"
uv run python -m app.cli verify                     # run the verification job once
"""

import argparse
import getpass
import secrets
import sys

from app.core.db import session_factory
from app.models.enums import Role


def _cmd_seed(_: argparse.Namespace) -> int:
    from app.services.seed import seed_reference_data

    with session_factory()() as db:
        r = seed_reference_data(db)
    print(
        f"Seeded: {r.cities} cities, {r.localities} localities, {r.settings} settings (new rows)."
    )
    return 0


def _cmd_create_admin(args: argparse.Namespace) -> int:
    from app.core.errors import AppError
    from app.services.auth import create_user

    password = args.password
    generated = False
    if args.generate_password:
        password = secrets.token_urlsafe(12)
        generated = True
    elif not password:
        password = getpass.getpass("Password (min 8 chars): ")
    if len(password) < 8:
        print("Password must be at least 8 characters.", file=sys.stderr)
        return 1
    with session_factory()() as db:
        try:
            user = create_user(
                db, email=args.email, password=password, full_name=args.name, role=Role.admin
            )
        except AppError as exc:
            print(exc.message, file=sys.stderr)
            return 1
        db.commit()
        print(f"Admin created: {user.email}")
    if generated:
        print(f"Generated password (shown once): {password}")
    return 0


def _cmd_verify(_: argparse.Namespace) -> int:
    from app.jobs.verify import main as verify_main

    return verify_main([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Double admin tools")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed", help="Seed cities, localities and platform settings (idempotent)")

    admin = sub.add_parser("create-admin", help="Create a Double admin user")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--password", help="Prompted for if omitted")
    admin.add_argument("--generate-password", action="store_true")

    sub.add_parser("verify", help="Run the redemption verification job once")

    args = parser.parse_args(argv)
    handlers = {"seed": _cmd_seed, "create-admin": _cmd_create_admin, "verify": _cmd_verify}
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
