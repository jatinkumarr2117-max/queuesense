
import json
import time
import statistics
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from pathlib import Path

BASE_URL = "http://127.0.0.1:8000"

# Load-test settings
USERS = 1000
MAX_WORKERS = 100
STAFF_CALLS = 20
TIMEOUT_SECONDS = 60

def api_request(method, path, payload=None):
    url = BASE_URL + path
    body = None

    headers = {"Content-Type": "application/json"}

    if payload is not None:
        body = json.dumps(payload).encode("utf-8")

    req = Request(
        url,
        data=body,
        headers=headers,
        method=method
    )

    start = time.perf_counter()

    try:
        with urlopen(req, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read().decode("utf-8")
            elapsed = time.perf_counter() - start

            try:
                data = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                data = raw

            return response.status, data, elapsed, None

    except HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")
        elapsed = time.perf_counter() - start

        try:
            data = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            data = raw

        return error.code, data, elapsed, str(error)

    except Exception as error:
        elapsed = time.perf_counter() - start
        return 0, None, elapsed, str(error)


def find_venue(node, expected_name):
    if isinstance(node, list):
        for item in node:
            result = find_venue(item, expected_name)
            if result:
                return result

    elif isinstance(node, dict):
        if node.get("name") == expected_name:
            venue_id = node.get("id") or node.get("venue_id")
            if venue_id is not None:
                return venue_id

        for value in node.values():
            result = find_venue(value, expected_name)
            if result:
                return result

    return None


def find_token_id(node):
    # Prefer an explicitly named token_id.
    if isinstance(node, dict):
        if node.get("token_id") is not None:
            return node["token_id"]

        for value in node.values():
            result = find_token_id(value)
            if result is not None:
                return result

    elif isinstance(node, list):
        for item in node:
            result = find_token_id(item)
            if result is not None:
                return result

    return None


def percentile(values, percent):
    if not values:
        return 0

    ordered = sorted(values)
    index = int((len(ordered) - 1) * percent)
    return ordered[index]


def run_batch(label, jobs, workers):
    print(f"\n--- {label} ---")
    start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda job: job(), jobs))

    total_time = time.perf_counter() - start

    successful = [
        result for result in results
        if 200 <= result[0] < 300
    ]

    failed = len(results) - len(successful)

    latencies = [
        result[2] for result in results
        if result[0] != 0
    ]

    print(f"Requests: {len(results)}")
    print(f"Successful: {len(successful)}")
    print(f"Failed: {failed}")
    print(f"Total time: {total_time:.2f} seconds")

    if latencies:
        print(f"Average response: {statistics.mean(latencies):.3f} seconds")
        print(f"Median response: {statistics.median(latencies):.3f} seconds")
        print(f"95th percentile: {percentile(latencies, 0.95):.3f} seconds")
        print(f"99th percentile: {percentile(latencies, 0.99):.3f} seconds")

    for result in results:
        if result[3]:
            print("Example error:", result[3])
            break

    return results


def main():
    print("=" * 55)
    print(" QUEUESENSE BACKEND LOAD TEST")
    print("=" * 55)

    # 1. Check backend availability.
    code, data, elapsed, error = api_request("GET", "/venues")

    if not 200 <= code < 300:
        print("Backend is not responding correctly.")
        print("Error:", error or data)
        return

    print("Backend connection: OK")

    # 2. Create a separate test venue.
    venue_name = "QueueSense Load Test " + datetime.now().strftime("%Y%m%d-%H%M%S")

    code, data, elapsed, error = api_request(
        "POST",
        "/venues",
        {
            "name": venue_name,
            "kind": "clinic",
            "counters": 20,
            "avg_service": 2.0
        }
    )

    if not 200 <= code < 300:
        print("Could not create test venue.")
        print("Response:", data)
        print("Error:", error)
        return

    # Find the new venue ID from the venue list.
    code, venues, elapsed, error = api_request("GET", "/venues")

    venue_id = find_venue(venues, venue_name)

    if venue_id is None:
        print("Could not identify the new test venue.")
        print("Venue response:", data)
        print("Venue list:", venues)
        return

    venue_path = quote(str(venue_id), safe="")
    print("Test venue created:", venue_name)
    print("Test venue ID:", venue_id)

    # 3. Simulate customers joining at the same time.
    print(f"\nPreparing {USERS} unique test customers...")

    customers = [
        {
            "venue_id": venue_id,
            "name": f"Load Test User {i + 1}",
            "phone": str(9000000000 + i),
            "priority": False,
            "travel_min": 15
        }
        for i in range(USERS)
    ]

    join_jobs = [
        lambda customer=customer: api_request(
            "POST", "/join", customer
        )
        for customer in customers
    ]

    join_results = run_batch(
        "CUSTOMER JOIN TEST",
        join_jobs,
        MAX_WORKERS
    )

    token_ids = []

    for result in join_results:
        code, response, elapsed, error = result

        if 200 <= code < 300:
            token_id = find_token_id(response)

            if token_id is not None:
                token_ids.append(token_id)

    print(f"\nTokens successfully identified: {len(token_ids)}")

    if not token_ids:
        print("No token IDs were found in the join responses.")
        print("Please save this output and share it for diagnosis.")
        print("The test venue may remain in your venue list.")
        return

    # 4. Simulate customers checking their token status.
    status_jobs = [
        lambda token_id=token_id: api_request(
            "GET", f"/status/{quote(str(token_id), safe='')}"
        )
        for token_id in token_ids
    ]

    run_batch(
        "CUSTOMER STATUS TEST",
        status_jobs,
        MAX_WORKERS
    )

    # 5. Test queue view.
    code, data, elapsed, error = api_request(
        "GET", f"/queue/{venue_path}"
    )

    print("\n--- QUEUE VIEW TEST ---")
    print("HTTP status:", code)
    print("Response time:", f"{elapsed:.3f} seconds")
    if error:
        print("Error:", error)

    # 6. Test multiple staff call-next requests.
    staff_jobs = [
        lambda: api_request(
            "POST", f"/call-next/{venue_path}"
        )
        for _ in range(min(STAFF_CALLS, len(token_ids)))
    ]

    run_batch(
        "CONCURRENT STAFF CALL-NEXT TEST",
        staff_jobs,
        min(STAFF_CALLS, MAX_WORKERS)
    )

    # 7. Finish the remaining test queue.
    # Each call completes the currently serving token and calls
    # the next waiting token. One extra call finishes the last one.
    print("\nFinishing the test queue...")

    drain_errors = 0

    for _ in range(len(token_ids) + 2):
        code, data, elapsed, error = api_request(
            "POST", f"/call-next/{venue_path}"
        )

        if not 200 <= code < 300:
            drain_errors += 1

    print("Queue-drain errors:", drain_errors)

    # 8. Close the test venue so it is not mistaken for a live venue.
    code, data, elapsed, error = api_request(
        "POST",
        f"/venues/{venue_path}/status",
        {"status": "closed"}
    )

    print("Test venue close status:", code)

    # 9. Report database file size.
    db_path = Path(__file__).resolve().parent / "queue.db"

    if db_path.exists():
        size_mb = db_path.stat().st_size / (1024 * 1024)
        print(f"SQLite database size: {size_mb:.2f} MB")
    else:
        print("Could not find backend/queue.db for size measurement.")

    print("\n" + "=" * 55)
    print(" LOAD TEST FINISHED")
    print("=" * 55)
    print("Customers attempted:", USERS)
    print("Tokens identified:", len(token_ids))
    print("Test venue:", venue_name)
    print("The test venue was closed after the test.")
    print("Test tokens are terminal records and will be")
    print("removed by the configured 24-hour cleanup.")
    print("\nReview the success rates and response times above.")


if __name__ == "__main__":
    main()
