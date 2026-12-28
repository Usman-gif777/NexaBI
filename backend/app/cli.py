"""Operator commands for account setup. Run on the server, from `backend/`:

    python -m app.cli create-user --email you@example.com --name "Your Name" --admin
    python -m app.cli grant-admin --email you@example.com
    python -m app.cli claim-legacy-projects --email you@example.com

Passwords are read from a prompt (never from the command line, so they do not land in shell history). These commands
need access to the server's database, which is the authorisation: there is no network endpoint behind them.
"""

import argparse
import getpass
import sys

from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.project import Project
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import AdminCreateUser
from app.services.auth_service import AuthService


def _create_user(args: argparse.Namespace) -> int:
    password = args.password or getpass.getpass("Password (min 8 characters): ")
    if not args.password and getpass.getpass("Repeat password: ") != password:
        print("The passwords do not match.", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        auth = AuthService(UserRepository(db), get_settings())
        user = auth.create_user(
            AdminCreateUser(email=args.email, display_name=args.name, password=password, is_admin=args.admin)
        )
        print(f"Created {'administrator' if user.is_admin else 'user'} {user.email}.")
    return 0


def _set_admin(args: argparse.Namespace, value: bool) -> int:
    with SessionLocal() as db:
        user = UserRepository(db).by_email(args.email.strip().lower())
        if user is None:
            print("No account with that email.", file=sys.stderr)
            return 1
        if not value:
            admins = db.scalar(select(func.count()).select_from(User).where(User.is_admin.is_(True), User.is_active.is_(True)))
            if user.is_admin and (admins or 0) <= 1:
                print("Refusing to remove the last administrator.", file=sys.stderr)
                return 1
        user.is_admin = value
        db.commit()
        print(f"{user.email} is {'now' if value else 'no longer'} an administrator.")
    return 0


def _claim(args: argparse.Namespace) -> int:
    """Assign projects that pre-date accounts (owner_id IS NULL) to one account, in a single transaction. Projects that
    already have an owner are never touched, so running it again claims nothing."""
    with SessionLocal() as db:
        user = UserRepository(db).by_email(args.email.strip().lower())
        if user is None:
            print("No account with that email.", file=sys.stderr)
            return 1
        waiting = db.scalar(select(func.count()).select_from(Project).where(Project.owner_id.is_(None))) or 0
        if waiting == 0:
            print("No unowned projects: nothing to claim.")
            return 0
        if not args.yes and input(f"Give {waiting} unowned project(s) to {user.email}? [y/N] ").strip().lower() != "y":
            print("Cancelled.")
            return 1
        res = db.execute(update(Project).where(Project.owner_id.is_(None)).values(owner_id=user.id))
        db.commit()
        print(f"Assigned {res.rowcount} project(s) to {user.email}.")
    return 0


def _ops(args: argparse.Namespace) -> int:
    from pathlib import Path

    from app.ops import backup as ops

    settings = get_settings()
    try:
        if args.command == "backup":
            root = Path(args.out or settings.backup_dir)
            root.mkdir(parents=True, exist_ok=True)
            made = ops.create_backup(settings, root)
            report = ops.verify_backup(made)  # a backup is only reported once it has been re-read successfully
            print(f"Backup written and verified: {made}\n{report}")
            if args.prune:
                print("Pruned:", ops.prune(root, settings.backup_keep) or "nothing")
        elif args.command == "verify-backup":
            print("OK", ops.verify_backup(Path(args.path)))
        else:
            print("Restored:", ops.restore_backup(Path(args.path), Path(args.target), database_url=args.database_url))
    except ops.BackupError as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create-user", help="create an account (works while self-registration is closed)")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--admin", action="store_true")
    c.add_argument("--password", help=argparse.SUPPRESS)  # for scripted tests only; prefer the prompt
    for name in ("grant-admin", "revoke-admin"):
        sub.add_parser(name).add_argument("--email", required=True)
    k = sub.add_parser("claim-legacy-projects", help="assign pre-accounts projects to one account")
    k.add_argument("--email", required=True)
    k.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    b = sub.add_parser("backup", help="back up the database and uploaded workbooks into a new folder")
    b.add_argument("--out", help="backup root (default: BACKUP_DIR)")
    b.add_argument("--prune", action="store_true", help="afterwards keep only the newest BACKUP_KEEP backups")
    v = sub.add_parser("verify-backup", help="check a backup's checksums and database integrity")
    v.add_argument("path")
    r = sub.add_parser("restore", help="restore a backup into a NEW, empty location (never over the live data)")
    r.add_argument("path")
    r.add_argument("--target", required=True, help="new folder for uploads (and database.sqlite)")
    r.add_argument("--database-url", help="PostgreSQL backups: URL of an empty target database")
    args = parser.parse_args(argv)
    if args.command == "create-user":
        return _create_user(args)
    if args.command == "grant-admin":
        return _set_admin(args, True)
    if args.command == "revoke-admin":
        return _set_admin(args, False)
    if args.command in {"backup", "verify-backup", "restore"}:
        return _ops(args)
    return _claim(args)


if __name__ == "__main__":
    raise SystemExit(main())
