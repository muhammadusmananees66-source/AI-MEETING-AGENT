#!/usr/bin/env python3
"""
Pre-flight environment verification.

Run before starting the API/worker in any environment (local, CI, or a
production container's entrypoint) to catch three classes of "worked on my
machine" failure before they become a 2am incident:

1. Installed package versions don't match what's pinned in requirements.txt
   (someone's local venv drifted, or a container image was built from a
   stale layer cache).
2. A required environment variable is missing or still a placeholder value
   (this repo's Settings class already validates JWT_SECRET_KEY isn't
   "changeme" at import time -- this script checks it and the other
   required vars BEFORE the app even tries to start, with a clearer error
   than a Pydantic validation traceback).
3. The database's applied migration doesn't match the code's latest
   migration (a deploy that shipped new model code without running
   `alembic upgrade head` first -- one of the most common causes of
   "works locally, 500s in prod").

Usage:
    python scripts/verify_environment.py
    python scripts/verify_environment.py --skip-db   # skip check #3 (e.g. no DB access yet)

Exit code 0 = all checks passed. Exit code 1 = at least one hard failure.
"""

import argparse
import importlib.metadata
import os
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS_PATH = REPO_ROOT / "backend" / "requirements.txt"
MIGRATIONS_DIR = REPO_ROOT / "backend" / "alembic" / "versions"

# Required at minimum for the app to start safely. This intentionally does
# NOT include every optional integration (GITHUB_TOKEN, SLACK_WEBHOOK_URL,
# OAuth client IDs) -- those degrade gracefully to "that feature is
# unavailable" per their own settings docstrings, which is correct
# behavior, not a startup failure.
REQUIRED_ENV_VARS = ["JWT_SECRET_KEY", "DATABASE_URL"]

PLACEHOLDER_VALUES = {"changeme", "secret", "replace_me", "todo", ""}


class CheckResult:
    def __init__(self, name: str) -> None:
        self.name = name
        self.passed: list[str] = []
        self.warnings: list[str] = []
        self.failures: list[str] = []

    @property
    def ok(self) -> bool:
        return not self.failures


def parse_requirements(path: Path) -> dict[str, str]:
    """Returns {package_name: pinned_version} from a requirements.txt,
    skipping comments, blank lines, and unpinned/extras lines this simple
    parser doesn't try to handle perfectly."""
    pinned: dict[str, str] = {}
    if not path.exists():
        return pinned

    pattern = re.compile(r"^([A-Za-z0-9_.\-]+)(\[[^\]]+\])?==([A-Za-z0-9_.\-]+)$")
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = pattern.match(line)
        if match:
            name = match.group(1).lower()
            pinned[name] = match.group(3)
    return pinned


def check_package_versions() -> CheckResult:
    result = CheckResult("Package versions vs requirements.txt")
    pinned = parse_requirements(REQUIREMENTS_PATH)

    if not pinned:
        result.warnings.append(
            f"Could not parse any pinned versions from {REQUIREMENTS_PATH}"
        )
        return result

    for package_name, expected_version in sorted(pinned.items()):
        try:
            installed_version = importlib.metadata.version(package_name)
        except importlib.metadata.PackageNotFoundError:
            result.failures.append(
                f"{package_name}: required (=={expected_version}) but NOT INSTALLED"
            )
            continue

        if installed_version == expected_version:
            result.passed.append(f"{package_name}=={installed_version}")
        else:
            result.failures.append(
                f"{package_name}: requirements.txt pins =={expected_version}, "
                f"but installed version is =={installed_version}"
            )

    return result


def check_required_env_vars() -> CheckResult:
    result = CheckResult("Required environment variables")

    for var_name in REQUIRED_ENV_VARS:
        value = os.environ.get(var_name)
        if value is None:
            result.failures.append(f"{var_name}: not set")
        elif value.strip().lower() in PLACEHOLDER_VALUES:
            result.failures.append(
                f"{var_name}: still set to a placeholder value ('{value}')"
            )
        else:
            result.passed.append(f"{var_name}: set")

    return result


def check_migration_state() -> CheckResult:
    result = CheckResult("Database migration state")

    latest_local_revision = _get_latest_local_revision()
    if latest_local_revision is None:
        result.warnings.append(f"No migration files found under {MIGRATIONS_DIR}")
        return result

    try:
        current_db_revision = _get_current_db_revision()
    except Exception as exc:  # noqa: BLE001 - DB may legitimately be unreachable pre-deploy
        result.warnings.append(
            f"Could not check DB migration state (DB unreachable?): {exc}"
        )
        return result

    if current_db_revision == latest_local_revision:
        result.passed.append(f"Database is at latest migration ({current_db_revision})")
    else:
        result.failures.append(
            f"Database is at revision '{current_db_revision}' but code expects "
            f"'{latest_local_revision}' -- run `alembic upgrade head` before starting the app."
        )

    return result


def _get_latest_local_revision() -> str | None:
    """Finds the migration with no other migration pointing to it as
    down_revision -- i.e. the head of the chain. Deliberately reads the
    files directly with a regex rather than importing Alembic's
    ScriptDirectory, so this script has zero dependency on the app's own
    (possibly-not-yet-installed) environment."""
    if not MIGRATIONS_DIR.exists():
        return None

    revisions: dict[str, str | None] = {}
    for path in MIGRATIONS_DIR.glob("*.py"):
        text = path.read_text()
        rev_match = re.search(
            r'^revision\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE
        )
        down_match = re.search(
            r'^down_revision\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE
        )
        if rev_match:
            revisions[rev_match.group(1)] = down_match.group(1) if down_match else None

    if not revisions:
        return None

    all_down_revisions = set(revisions.values())
    heads = [rev for rev in revisions if rev not in all_down_revisions]
    # If the chain is well-formed there's exactly one head; if not, this
    # picks the first and the migration-state check just won't be fully
    # trustworthy -- an ill-formed migration chain is a real problem this
    # script surfaces indirectly rather than needing to fully solve.
    return heads[0] if heads else None


def _get_current_db_revision() -> str:
    """Queries the DB's alembic_version table directly via a plain sync
    connection (psycopg2/sqlite3), avoiding a dependency on the async
    engine / app settings machinery so this check works even before the
    rest of the app's config has been validated."""
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not set")

    if database_url.startswith("sqlite"):
        import sqlite3

        db_path = database_url.split("///")[-1]
        conn = sqlite3.connect(db_path)
        try:
            cursor = conn.execute("SELECT version_num FROM alembic_version LIMIT 1")
            row = cursor.fetchone()
            if row is None:
                raise RuntimeError("alembic_version table is empty")
            return row[0]
        finally:
            conn.close()

    # Postgres: use psycopg2 if available, converting the async DSN scheme.
    import psycopg2

    sync_url = database_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = psycopg2.connect(sync_url)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT version_num FROM alembic_version LIMIT 1")
            row = cur.fetchone()
            if row is None:
                raise RuntimeError("alembic_version table is empty")
            return row[0]
    finally:
        conn.close()


def print_result(result: CheckResult) -> None:
    print(f"\n{result.name}")
    print("-" * len(result.name))
    for line in result.passed:
        print(f"  \u2713 {line}")
    for line in result.warnings:
        print(f"  ! {line}")
    for line in result.failures:
        print(f"  \u2717 {line}")
    if not (result.passed or result.warnings or result.failures):
        print("  (nothing to check)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-db", action="store_true", help="Skip the migration-state check"
    )
    args = parser.parse_args()

    checks = [check_package_versions(), check_required_env_vars()]
    if not args.skip_db:
        checks.append(check_migration_state())

    for result in checks:
        print_result(result)

    hard_failures = [r for r in checks if not r.ok]

    print("\n" + "=" * 40)
    if hard_failures:
        print(
            f"FAILED: {len(hard_failures)} check(s) have hard failures. Do not deploy."
        )
        return 1

    print("PASSED: all checks succeeded (warnings, if any, are advisory).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
