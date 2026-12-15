#!/usr/bin/env python3
"""
Create or rotate the login credentials of an admin account.

Must run inside the app container (argon2/asyncpg only exist in the app
image), which is also where .envs/<env>/.env.app -- and therefore SECRET_KEY
-- is available:

    docker exec -i <container> python script/security/set_admin_credentials.py ...

Three modes, resolved from --rotate-from, then --email, then creation:

  * --rotate-from admin@old.com --email admin@new.com
        Move the existing admin account to the new email and reset its
        password. The account id, wallet and audit trail are preserved.
  * --email admin@x.com
        Reset the password of that account if it exists (creating it as an
        admin if it does not).
  * neither
        Create a brand new admin account.

The password is never echoed to stdout or written to logs unless --generate
was used, in which case it is printed exactly once at the end.
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import secrets
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import database  # noqa: E402

# Character set: unambiguous alphanumerics plus safe specials. Ambiguous
# glyphs (0/O, 1/l/I) are excluded so the password can be transcribed from a
# terminal without mistakes.
PASSWORD_ALPHABET = (
    string.ascii_uppercase.replace("O", "").replace("I", "")
    + string.ascii_lowercase.replace("o", "").replace("l", "")
    + string.digits.replace("0", "").replace("1", "")
    + "!@#%^&*-_=+"
)

MIN_PASSWORD_LENGTH = 12


def fail(msg: str) -> None:
    print(f"❌ {msg}")


def ok(msg: str) -> None:
    print(f"✅ {msg}")


def warn(msg: str) -> None:
    print(f"⚠️  {msg}")


def get_hasher():
    """Return the app's own password hasher.

    Reusing Auth keeps the argon2 parameters identical to the ones
    verify_password() expects at login. The fallback is constructed exactly
    like src/core/auth.py does, for the case where SECRET_KEY is unavailable
    (it is only needed to mint tokens, not to hash).
    """
    try:
        from src.core.auth import auth

        return auth.hash_password
    except Exception:  # pragma: no cover - depends on container env
        from passlib.context import CryptContext

        return CryptContext(schemes=["argon2"], deprecated="auto").hash


def generate_password(length: int = 24) -> str:
    return "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))


def resolve_password(args: argparse.Namespace) -> tuple[str, bool]:
    """Return (password, generated)."""
    if args.generate:
        return generate_password(args.password_length), True

    if args.password:
        warn(
            "--password puts the secret in argv and shell history; "
            "prefer --password-stdin"
        )
        return args.password, False

    if args.password_stdin:
        data = sys.stdin.readline().rstrip("\n")
        if not data:
            fail("No password received on stdin")
            sys.exit(2)
        return data, False

    if not sys.stdin.isatty():
        fail(
            "No password source. Pass --password-stdin, --generate, or run "
            "with a TTY to be prompted."
        )
        sys.exit(2)

    first = getpass.getpass("New admin password: ")
    if first != getpass.getpass("Confirm password: "):
        fail("Passwords did not match")
        sys.exit(2)
    return first, False


async def find_account(email: str) -> dict | None:
    rows = await database.select(
        "SELECT id, email, first_name, last_name, account_type, is_active "
        "FROM accounts WHERE email = $1",
        (email,),
    )
    return rows[0] if rows else None


async def rotate_email(account: dict, new_email: str) -> None:
    """Move an existing account to a new email address."""
    clash = await find_account(new_email)
    if clash:
        fail(
            f"{new_email} already belongs to account "
            f"{clash['id']} ({clash['email']}). Resolve that first."
        )
        sys.exit(2)

    await database.commit(
        "UPDATE accounts SET email = $1, updated_at = NOW() WHERE id = $2",
        (new_email, account["id"]),
    )
    ok(f"Email rotated: {account['email']} → {new_email}")


async def apply_credentials(
    account: dict | None, email: str, password_hash: str, args: argparse.Namespace
) -> None:
    if account:
        await database.commit(
            "UPDATE accounts SET password_hash = $1, account_type = 'admin', "
            "is_active = true, updated_at = NOW() WHERE id = $2",
            (password_hash, account["id"]),
        )
        ok(f"Password reset for {email} ({account['id']})")
        return

    await database.commit(
        "INSERT INTO accounts (email, password_hash, account_type, "
        "first_name, last_name, is_active) "
        "VALUES ($1, $2, 'admin', $3, $4, true)",
        (email, password_hash, args.first_name, args.last_name),
    )
    ok(f"Admin account created: {email}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", help="Email the admin should log in with.")
    parser.add_argument(
        "--rotate-from",
        help="Existing admin email to move to --email (keeps the account id).",
    )
    parser.add_argument("--password", help="Password (discouraged: leaks via argv).")
    parser.add_argument(
        "--password-stdin", action="store_true", help="Read the password from stdin."
    )
    parser.add_argument(
        "--generate",
        action="store_true",
        help="Generate a random password and print it once at the end.",
    )
    parser.add_argument("--password-length", type=int, default=24)
    parser.add_argument("--first-name", default="Admin")
    parser.add_argument("--last-name", default="User")
    parser.add_argument("--yes", action="store_true", help="Skip confirmation.")
    args = parser.parse_args()

    if args.rotate_from and not args.email:
        fail("--rotate-from requires --email")
        return 2
    if not args.email and not args.rotate_from:
        fail("Provide --email (and optionally --rotate-from), or nothing to create.")
        return 2

    password, generated = resolve_password(args)
    if len(password) < MIN_PASSWORD_LENGTH:
        fail(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters "
            f"(got {len(password)})."
        )
        return 2

    target_email = (args.email or args.rotate_from).strip().lower()

    await database.initialize()
    try:
        account = None
        if args.rotate_from:
            account = await find_account(args.rotate_from.strip().lower())
            if not account:
                fail(f"No account found for {args.rotate_from}")
                return 2
            if account.get("account_type") != "admin":
                fail(
                    f"{args.rotate_from} is "
                    f"{account.get('account_type')}, not admin. Refusing to "
                    "promote implicitly."
                )
                return 2
        else:
            account = await find_account(target_email)

        action = "create" if not account else "update"
        if account and account.get("account_type") != "admin" and not args.rotate_from:
            if not args.yes:
                warn(
                    f"{target_email} exists as {account.get('account_type')}; "
                    "it will be promoted to admin."
                )
        print(f"About to {action} admin credentials for {target_email}.")
        if not args.yes and sys.stdin.isatty():
            if input("Continue? [y/N] ").strip().lower() not in ("y", "yes"):
                fail("Aborted.")
                return 1

        if args.rotate_from:
            await rotate_email(account, target_email)

        await apply_credentials(account, target_email, get_hasher()(password), args)
    finally:
        await database.close()

    ok("Done.")
    if generated:
        print()
        print(f"🔑 Generated password for {target_email}: {password}")
        print("   Store it in a password manager now; it is not recoverable.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()) or 0)