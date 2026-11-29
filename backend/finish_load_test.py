
import json
import time
import statistics
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from db import connect

BASE_URL = "http://127.0.0.1:8000"
VENUE_ID = "queuesenselo-7210"
MAX_WORKERS = 100
STAFF_CALLS = 20


def api_request(method, path):
    request = Request(
        BASE_URL + path,
        method=method,
        headers={"Content-Type": "application/json"}
    )

    start = time.perf_counter()

    try:
        with urlopen(request, timeout=60) as response:
            data = response.read().decode("utf-8")
            elapsed = time.perf_counter() - start
            return response.status, json.loads(data) if data else {}, elapsed, None

    except HTTPError as error:
        elapsed = time.perf_counter() - start
        return error.code, None, elapsed, str(error)

    except Exception as error:
        elapsed = time.perf_counter() - start
        return 0, None, elapsed, str(error)


def run_test(label, jobs):
    print(f"\n--- {label} ---")
    start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(lambda job: job(), jobs))

    total = time.perf_counter() - start

    successful = [r for r in results if 200 <= r[0] < 300]
    failed = len(results) - len(successful)

    latencies = [r[2] for r in results if r[0] != 0]

    print("Requests:", len(results))
    print("Successful:", len(successful))
    print("Failed:", failed)
    print(f"Total time: {total:.2f} seconds")

    if latencies:
        print(f"Average response: {statistics.mean(latencies):.3f} seconds")
        print(f"Median response: {statistics.median(latencies):.3f} seconds")
        print(f"95th percentile: {sorted(latencies)[int((len(latencies)-1)*0.95)]:.3f} seconds")

    for result in results:
        if result[3]:
            print("Example error:", result[3])
            break

    return results


def main():
    print("=" * 55)
    print(" QUEUESENSE FINAL LOAD TEST")
    print("=" * 55)

    # Confirm the temporary venue exists.
    code, queue, elapsed, error = api_request(
        "GET", f"/queue/{VENUE_ID}"
    )

    if code != 200:
        print("Could not access the test queue:", error or queue)
        return

    waiting = queue.get("waiting", [])

    # The actual token identifier is named 'id'.
    token_ids = [
        item["id"] for item in waiting
        if isinstance(item, dict) and item.get("id") is not None
    ]

    print("Waiting records found:", len(waiting))
    print("Token IDs identified:", len(token_ids))

    if not token_ids:
        print("No test tokens found. Stopping.")
        return

    # Test 1: all customers check their token status.
    status_jobs = [
        lambda token_id=token_id: api_request(
            "GET", f"/status/{token_id}"
        )
        for token_id in token_ids
    ]

    run_test("CUSTOMER STATUS TEST", status_jobs)

    # Test 2: simultaneous staff call-next requests.
    staff_jobs = [
        lambda: api_request(
            "POST", f"/call-next/{VENUE_ID}"
        )
        for _ in range(STAFF_CALLS)
    ]

    run_test("CONCURRENT STAFF CALL-NEXT TEST", staff_jobs)

    # Test 3: check queue after staff operations.
    code, data, elapsed, error = api_request(
        "GET", f"/queue/{VENUE_ID}"
    )

    print("\n--- QUEUE AFTER STAFF TEST ---")
    print("HTTP status:", code)
    print(f"Response time: {elapsed:.3f} seconds")

    if code == 200:
        print("Waiting:", data.get("counts", {}).get("waiting"))
        print("Serving:", len(data.get("serving", [])))
    else:
        print("Error:", error or data)

    # Test 4: remove ONLY this temporary test venue and its records.
    print("\n--- CLEANING TEMPORARY TEST DATA ---")

    try:
        with connect(immediate=True) as connection:
            venue = connection.execute(
                "SELECT name FROM venues WHERE id = ?",
                (VENUE_ID,)
            ).fetchone()

            if venue is None or not venue["name"].startswith(
                "QueueSense Load Test "
            ):
                raise RuntimeError(
                    "Safety check failed. Venue name did not match."
                )

            connection.execute(
                """
                DELETE FROM messages
                WHERE venue_id = ?
                   OR token_id IN (
                       SELECT id FROM tokens WHERE venue_id = ?
                   )
                """,
                (VENUE_ID, VENUE_ID)
            )

            deleted_tokens = connection.execute(
                "DELETE FROM tokens WHERE venue_id = ?",
                (VENUE_ID,)
            ).rowcount

            connection.execute(
                "DELETE FROM venues WHERE id = ?",
                (VENUE_ID,)
            )

        print("Deleted temporary test tokens:", deleted_tokens)
        print("Deleted temporary test venue:", VENUE_ID)

    except Exception as error:
        print("CLEANUP FAILED:", error)
        print("The temporary test data may still exist.")
        return

    # Verify database integrity.
    with connect() as connection:
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

    print("SQLite integrity:", integrity)

    print("\n" + "=" * 55)
    print(" FINAL LOAD TEST FINISHED")
    print("=" * 55)


if __name__ == "__main__":
    main()
