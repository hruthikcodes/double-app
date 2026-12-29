"""Command-line tools.

uv run python -m app.cli seed                       # the first cities and areas, settings
uv run python -m app.cli create-admin --email a@b.c --name "Asha"
uv run python -m app.cli reset-link --email a@b.c   # one-time link to choose a new password
uv run python -m app.cli verify                     # run the verification job once
uv run python -m app.cli demo [--with-activity]     # demo accounts (logins saved outside the repo)
"""

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path
from typing import TYPE_CHECKING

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


def _cmd_reset_link(args: argparse.Namespace) -> int:
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.models import User
    from app.services import audit
    from app.services.auth import create_reset_link

    with session_factory()() as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().lower()))
        if user is None or not user.is_active:
            print("No active account has that email.", file=sys.stderr)
            return 1
        link = create_reset_link(db, user)
        audit.record(
            db,
            actor_id=None,
            action="user.reset_link_created",
            entity_type="user",
            entity_id=user.id,
            data={"by": "command line"},
        )
        db.commit()
    minutes = get_settings().password_reset_minutes
    print(f"Send this only to {user.full_name} ({user.email}). It works once, for {minutes} min:")
    print(link)
    return 0


if TYPE_CHECKING:
    from app.services.demo import DemoResult

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOGINS_FILE = Path.home() / "double-demo-logins.txt"


def _write_private(path: Path, text: str) -> None:
    """Create or replace `path` as owner-only (0600), never briefly world-readable."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        if hasattr(os, "fchmod"):  # POSIX; Windows has no owner/group/other mode bits
            os.fchmod(fh.fileno(), 0o600)
        fh.write(text)


def _save_logins(target: Path, result: "DemoResult", title: str) -> None:
    width = max(len(login.email) for login in result.logins)
    lines = [f"{title} (shown once; keep this file private)", ""]
    lines += [
        f"{lg.email.ljust(width)}  {lg.password}  {lg.role:<15} {lg.who}" for lg in result.logins
    ]
    if result.activity:
        lines += ["", result.activity]
    text = "\n".join(lines) + "\n"
    _write_private(target, text)
    print(text)
    print(f"Saved to {target} (chmod 600).")


def _cmd_demo(args: argparse.Namespace) -> int:
    from app.services.demo import seed_demo
    from app.services.demo_launch import seed_launch_demo

    target = Path(args.logins_file).expanduser().resolve()
    if target == REPO_ROOT or REPO_ROOT in target.parents:
        print("Save the demo logins outside the repository.", file=sys.stderr)
        return 1
    with session_factory()() as db:
        result = seed_demo(db, with_activity=args.with_activity)
        launch = seed_launch_demo(db, with_activity=args.with_activity) if args.launch else None
    if launch is not None:
        launch_target = target.with_name(f"{target.stem}-launch{target.suffix}")
        if launch.created:
            _save_logins(launch_target, launch, "NextBanyan Launch Campaigns demo logins")
        else:
            print(f"Launch demo already exists. Its logins were saved to {launch_target}.")
    if not result.created:
        print(f"Demo data already exists. Its logins were saved when it was created ({target}).")
        return 0
    _save_logins(target, result, "NextBanyan demo logins")
    return 0


def _cmd_verify(_: argparse.Namespace) -> int:
    from app.jobs.verify import main as verify_main

    return verify_main([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="NextBanyan admin tools")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed", help="Add the first cities and areas, and missing settings")

    admin = sub.add_parser("create-admin", help="Create a NextBanyan admin user")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--password", help="Prompted for if omitted")
    admin.add_argument("--generate-password", action="store_true")

    reset = sub.add_parser(
        "reset-link",
        help="Create a one-time link for someone who forgot their password",
    )
    reset.add_argument("--email", required=True)

    sub.add_parser("verify", help="Run the redemption verification job once")

    demo = sub.add_parser(
        "demo", help="Create demo accounts: admin, Café Mocha, a cashier and 5 influencers"
    )
    demo.add_argument(
        "--with-activity",
        action="store_true",
        help="Also add a live campaign with deals, codes, bills and a payment",
    )
    demo.add_argument(
        "--launch",
        action="store_true",
        help=(
            "Also add a film studio and 8 Telugu pages for Launch Campaigns "
            "(with --with-activity: a running movie campaign)"
        ),
    )
    demo.add_argument(
        "--logins-file",
        default=str(DEFAULT_LOGINS_FILE),
        help="Where to save the logins, outside the repo (default: ~/double-demo-logins.txt)",
    )

    args = parser.parse_args(argv)
    handlers = {
        "seed": _cmd_seed,
        "create-admin": _cmd_create_admin,
        "reset-link": _cmd_reset_link,
        "verify": _cmd_verify,
        "demo": _cmd_demo,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
