import argparse
import getpass
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from web_backend.app import create_app
from web_backend.auth import bootstrap_user


def main(argv=None):
    parser = argparse.ArgumentParser(description="Initialize the private pCrawler web platform and manage local accounts.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init-db", help="initialize the local platform database and session secret")
    create = subparsers.add_parser("create-user", help="create an administrator or researcher account")
    create.add_argument("--username", required=True)
    create.add_argument("--role", choices=["admin", "researcher"], required=True)
    args = parser.parse_args(argv)
    app = create_app()
    if args.command == "init-db":
        print("Platform database initialized")
        return
    first = getpass.getpass("Password (14 characters minimum): ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise SystemExit("Passwords do not match")
    try:
        user_id = bootstrap_user(app.config["DATABASE_PATH"], args.username, first, args.role)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    print(f"Created {args.role} account {args.username.strip().casefold()} ({user_id})")


if __name__ == "__main__":
    main()
