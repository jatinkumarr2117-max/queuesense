
"""
QueueSense isolated concurrency stress test.

Tests:
1. Simultaneous registrations with different phone numbers.
2. Simultaneous duplicate registrations with the same phone number.
3. Duplicate queue-number detection.

The main queue.db is never used or modified.
"""

import os
import sys
import tempfile
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT))

TEMP_DIR = tempfile.TemporaryDirectory(
    prefix="queuesense_concurrency_"
)

os.environ["QS_DB"] = str(
    Path(TEMP_DIR.name) / "concurrency_test.db"
)

os.environ["QS_AUTH_SECRET"] = (
    "queuesense_isolated_concurrency_test_secret_2026"
)

import db
import services


def get_venue_id():
    venues = services.venue_list()

    if not venues:
        raise RuntimeError("No test venues were initialized.")

    venue = venues[0]

    if isinstance(venue, dict):
        return venue["id"]

    raise RuntimeError("Unexpected venue data format.")


def run_registration(venue_id, index, phone):
    try:
        result = services.join(
            venue_id=venue_id,
            name=f"Concurrency Test {index}",
            phone=phone
        )

        return {
            "success": True,
            "number": result["number"],
            "token_id": result["token_id"]
        }

    except Exception as exc:
        return {
            "success": False,
            "error": str(exc)
        }


def test_parallel_unique_registrations(venue_id):
    print("\nTEST 1: Parallel unique registrations")

    total = 30
    barrier = threading.Barrier(total)

    def worker(index):
        phone = str(9000000000 + index)

        barrier.wait(timeout=20)

        return run_registration(
            venue_id,
            index,
            phone
        )

    results = []

    with ThreadPoolExecutor(max_workers=total) as executor:
        futures = [
            executor.submit(worker, i)
            for i in range(total)
        ]

        for future in as_completed(futures):
            results.append(future.result())

    successful = [
        item for item in results
        if item["success"]
    ]

    numbers = [
        item["number"]
        for item in successful
    ]

    unique_numbers = set(numbers)

    print("Registrations attempted:", total)
    print("Successful:", len(successful))
    print("Failed:", total - len(successful))
    print("Unique queue numbers:", len(unique_numbers))

    if len(successful) != total:
        print("FAIL: Some unique registrations failed.")
        return False

    if len(unique_numbers) != total:
        print("FAIL: Duplicate queue numbers detected.")
        return False

    print("PASS: All unique registrations received unique numbers.")
    return True


def test_parallel_duplicate_registration(venue_id):
    print("\nTEST 2: Parallel duplicate registrations")

    total = 10
    duplicate_phone = "9888888888"

    barrier = threading.Barrier(total)

    def worker(index):
        barrier.wait(timeout=20)

        return run_registration(
            venue_id,
            index + 100,
            duplicate_phone
        )

    results = []

    with ThreadPoolExecutor(max_workers=total) as executor:
        futures = [
            executor.submit(worker, i)
            for i in range(total)
        ]

        for future in as_completed(futures):
            results.append(future.result())

    successful = [
        item for item in results
        if item["success"]
    ]

    print("Registrations attempted:", total)
    print("Successful:", len(successful))
    print("Rejected:", total - len(successful))

    if len(successful) != 1:
        print(
            "FAIL: Expected exactly one successful "
            "registration for the same phone number."
        )
        return False

    print("PASS: Duplicate registration protection works.")
    return True


def test_database_integrity():
    print("\nTEST 3: Database integrity")

    with db.connect() as connection:
        result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    if not result or result[0] != "ok":
        print("FAIL: SQLite integrity check.")
        return False

    if foreign_key_errors:
        print("FAIL: Foreign-key violations:", foreign_key_errors)
        return False

    print("PASS: SQLite integrity and foreign keys.")
    return True


def main():
    print("=" * 55)
    print(" QUEUESENSE CONCURRENCY STRESS TEST")
    print(" ISOLATED TEMPORARY DATABASE")
    print("=" * 55)

    try:
        db.init()
        venue_id = get_venue_id()

        results = [
            test_parallel_unique_registrations(venue_id),
            test_parallel_duplicate_registration(venue_id),
            test_database_integrity()
        ]

        passed = sum(results)
        failed = len(results) - passed

        print("\n" + "=" * 55)
        print("CONCURRENCY TEST SUMMARY")
        print("=" * 55)
        print("Passed:", passed)
        print("Failed:", failed)

        if failed:
            print("RESULT: FAIL")
            return 1

        print("RESULT: ALL TESTS PASSED")
        return 0

    except Exception as exc:
        print("\nFATAL TEST ERROR:", repr(exc))
        return 1

    finally:
        TEMP_DIR.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
