"""Create, list and revoke the chat's invite codes (T3.3); for the owner, on the app's computer.

`create` prints the new code once: give it to the tester and keep it nowhere else; the app stores
only its hash. `list` shows each code's short id, creation day and steps used today. `revoke <id>`
deletes the code's record (at least the first 8 characters of its id).

Run: python -m scripts.invite_codes create | list | revoke <id>
"""

import argparse

from src import access, config


def main(argv: list[str] | None = None) -> int:
    """Run one command on the invite file and return the exit code (0 means done)."""
    parser = argparse.ArgumentParser(description="Manage the chat's invite codes (T3.3).")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create", help="create a code and print it once")
    commands.add_parser("list", help="list codes by short id, never the code")
    revoke = commands.add_parser("revoke", help="delete one code by its id")
    revoke.add_argument(
        "id",
        help=f"the code's id from 'list' (at least {config.INVITE_REVOKE_MIN_CHARS} characters)",
    )
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except access.BrokenStore:
        print(
            f"The invite file {config.INVITE_CODES_FILE} cannot be read. Move it aside to start "
            "again with no codes (every code it held stops working)."
        )
        return 2
    except OSError as exc:
        # E.g. the app holds the lock longer than the wait, or Windows refuses the file swap.
        print(f"The invite file is busy or locked ({type(exc).__name__}). Please try again.")
        return 3


def _run(args: argparse.Namespace) -> int:
    """Carry out the parsed command and return the exit code."""

    if args.command == "create":
        code = access.create_code()
        print("New invite code (shown only now, the app keeps only its hash):")
        print(code)
        print(
            f"Limits: {config.INVITE_DAILY_LIMIT_PER_CODE} steps a day for the code, "
            f"{config.INVITE_DAILY_LIMIT_PER_SESSION} per browser session."
        )
        return 0
    if args.command == "list":
        codes = access.list_codes()
        if not codes:
            print("No active invite codes.")
        for entry in codes:
            print(f"{entry['id']}  created {entry['created']}  used today {entry['used_today']}")
        return 0
    if access.revoke(args.id):
        print("Revoked.")
        return 0
    print("No single code has this id; nothing was revoked.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
