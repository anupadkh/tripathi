"""Migrate a SQLite snapshot into a new file, preserving the original database.

Run from the project root with the project's Python environment.
    python scripts/migrate_sqlite.py --source backup.sqlite3 --owner-id 1

Use --owner-id only after confirming the company for all unassigned records.
"""

import argparse
from contextlib import closing
from datetime import datetime
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
TRANSACTIONS = (
    "invoices_invoice", "invoices_payment", "invoices_openingbalance",
    "operations_customerreceipt",
)


def copy_database(source, target):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)


def check_integrity(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed.")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Foreign-key check failed.")


def assign_owners(db, owner_id):
    if owner_id is not None:
        owner = db.execute("SELECT name FROM invoices_owner WHERE id = ?", (owner_id,)).fetchone()
        if owner is None:
            raise ValueError(f"Owner {owner_id} does not exist.")
        print(f"Assigning unassigned records to owner {owner_id} ({owner[0]}).")
    for table in TRANSACTIONS:
        count = db.execute(f"SELECT COUNT(*) FROM {table} WHERE owner_id IS NULL").fetchone()[0]
        if count and owner_id is None:
            raise ValueError(f"{table} has {count} unassigned rows. Confirm their company and pass --owner-id.")
        if count:
            db.execute(f"UPDATE {table} SET owner_id = ? WHERE owner_id IS NULL", (owner_id,))
        print(f"{table}: {count} assigned")
    mismatch = db.execute("""
        SELECT 1 FROM operations_customerreceipt r
        JOIN invoices_payment p ON p.id = r.legacy_payment_id
        WHERE r.owner_id != p.owner_id LIMIT 1
    """).fetchone()
    if mismatch:
        raise ValueError("A receipt and its linked payment belong to different companies.")


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def verify_original_rows(db, original, owner_id):
    db.execute("ATTACH DATABASE ? AS original", (original.as_uri() + "?mode=ro",))
    tables = db.execute("""
        SELECT name FROM original.sqlite_master
        WHERE type = 'table' AND name NOT GLOB 'sqlite_*'
    """).fetchall()
    for (name,) in tables:
        table = quote(name)
        columns = [row[1] for row in db.execute(f"PRAGMA original.table_info({table})")]
        if name == "invoices_usersystem" and "unpost_pin_hash" in columns:
            # Migration 0037 removes user PINs. Never silently discard a configured PIN.
            if db.execute("SELECT 1 FROM original.invoices_usersystem WHERE unpost_pin_hash != ''").fetchone():
                raise ValueError("User PINs exist. Review the transition to company PINs before migrating.")
            columns.remove("unpost_pin_hash")
        fields = ", ".join(map(quote, columns))
        expected = [
            "COALESCE(owner_id, ?)" if name in TRANSACTIONS and col == "owner_id" else quote(col)
            for col in columns
        ]
        params = (owner_id,) if name in TRANSACTIONS and "owner_id" in columns else ()
        missing = db.execute(
            f"SELECT {', '.join(expected)} FROM original.{table} "
            f"EXCEPT SELECT {fields} FROM main.{table} LIMIT 1", params
        ).fetchone()
        if missing is not None:
            raise ValueError(f"Original data changed or disappeared in {name}.")
        if name in TRANSACTIONS or name == "invoices_items":
            before = db.execute(f"SELECT COUNT(*) FROM original.{table}").fetchone()[0]
            after = db.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
            if before != after:
                raise ValueError(f"Unexpected row count in {name}: {before} -> {after}")
            print(f"{name}: {after} rows verified")


def migrate(source, output, owner_id):
    if not source.is_file():
        raise ValueError(f"Source does not exist: {source}")
    if output.exists() or output.is_symlink():
        raise ValueError(f"Choose a new output filename: {output}")
    with tempfile.TemporaryDirectory(prefix=".sqlite-migration-", dir=output.parent) as folder:
        original = Path(folder) / "original.sqlite3"
        staged = Path(folder) / "staged.sqlite3"
        copy_database(source, original)
        with closing(sqlite3.connect(original)) as db:
            check_integrity(db)
            if not db.execute("SELECT 1 FROM django_migrations WHERE app='invoices'").fetchone():
                raise ValueError("Expected a Tripathi database with invoice migrations.")
        copy_database(original, staged)
        env = dict(os.environ, DJANGO_DB_PATH=str(staged), DJANGO_SETTINGS_MODULE="foam_industry.settings")
        env.pop("POSTGRES_DB", None)
        subprocess.run([sys.executable, str(ROOT / "manage.py"), "migrate", "--noinput"],
                       cwd=ROOT, env=env, check=True)
        with closing(sqlite3.connect(staged, uri=True)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                assign_owners(db, owner_id)
                verify_original_rows(db, original, owner_id)
                check_integrity(db)
            db.execute("DETACH DATABASE original")
            db.execute("PRAGMA journal_mode=DELETE")
        # A hard link publishes the complete file atomically and fails if output already exists.
        os.link(staged, output)
    print(f"Verified database: {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "backup.sqlite3")
    parser.add_argument("--output", type=Path, default=ROOT / f"migrated-{datetime.now():%Y%m%d-%H%M%S}.sqlite3")
    parser.add_argument("--owner-id", type=int, help="Confirmed owner for all unassigned transactions")
    args = parser.parse_args()
    try:
        migrate(args.source.resolve(), args.output.absolute(), args.owner_id)
    except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Migration stopped: {error}\n")


if __name__ == "__main__":
    main()
