
import os
import sys
import uuid
import tempfile
import traceback
from pathlib import Path

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def unique_phone():
    import time
    return str(7000000000 + (time.time_ns() % 2999999999))


def expect_http_error(function, expected_status):
    from fastapi import HTTPException

    try:
        function()
    except HTTPException as exc:
        check(
            exc.status_code == expected_status,
            f"Expected HTTP {expected_status}, got {exc.status_code}: {exc.detail}"
        )
        return

    raise AssertionError(
        f"Expected HTTPException with status {expected_status}"
    )


def run():
    import db
    import services

    db.init()

    venue_id = "isolated-queue-" + uuid.uuid4().hex[:12]

    with db.connect(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO venues (
                id, name, kind, counters, avg_service, status
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                venue_id,
                "Isolated Queue Test Venue",
                "Test",
                2,
                5,
                "open"
            )
        )

    # Registration
    first = services.join(
        venue_id,
        "Queue Test One",
        unique_phone(),
        travel_min=10
    )

    second = services.join(
        venue_id,
        "Queue Test Two",
        unique_phone(),
        travel_min=15
    )

    first_id = first["token_id"]
    second_id = second["token_id"]

    check(first_id is not None, "First token was not created")
    check(second_id is not None, "Second token was not created")
    check(first["access_key"], "Customer access key missing")

    # Customer status
    status = services.customer_status(first_id)
    check(status["token_id"] == first_id, "Incorrect customer status")

    # Public queue
    public = services.public_queue(venue_id)
    check(public["venue_id"] == venue_id, "Incorrect public queue venue")

    # Staff queue
    staff = services.staff_queue(venue_id)
    check(
        any(t["id"] == first_id for t in staff["tokens"]),
        "First token missing from staff queue"
    )

    # Call next
    called = services.call_next(venue_id)
    check(called["called"] is not None, "No customer was called")

    called_id = called["called"]["id"]

    check(
        called_id in (first_id, second_id),
        "Unexpected customer was called"
    )

    # Finish serving customer
    check(
        services.finish_token(called_id)["ok"],
        "Could not finish token"
    )

    # Cancel remaining customer
    remaining_id = second_id if called_id == first_id else first_id

    check(
        services.cancel(remaining_id)["ok"],
        "Could not cancel token"
    )

    with db.connect() as conn:
        finished = conn.execute(
            "SELECT status FROM tokens WHERE id=?",
            (called_id,)
        ).fetchone()

        cancelled = conn.execute(
            "SELECT status FROM tokens WHERE id=?",
            (remaining_id,)
        ).fetchone()

    check(finished["status"] == "done", "Finished status incorrect")
    check(cancelled["status"] == "cancelled", "Cancelled status incorrect")

    # Customer messages
    messages = services.messages(called_id)
    check(len(messages) > 0, "Customer messages missing")

    # Confirmation workflow
    confirmation_patient = services.join(
        venue_id,
        "Queue Confirmation Test",
        unique_phone()
    )

    confirmation_id = confirmation_patient["token_id"]

    with db.connect(immediate=True) as conn:
        conn.execute(
            "UPDATE tokens SET asked_still=1 WHERE id=?",
            (confirmation_id,)
        )

    check(
        services.confirm(confirmation_id)["ok"],
        "Customer confirmation failed"
    )

    # Closed venue protection
    services.set_venue(venue_id, "status", "closed")

    try:
        expect_http_error(
            lambda: services.join(
                venue_id,
                "Closed Venue Test",
                unique_phone()
            ),
            409
        )
    finally:
        services.set_venue(venue_id, "status", "open")

    # Invalid venue
    expect_http_error(
        lambda: services.public_queue("nonexistent-venue"),
        404
    )

    print("PASS: Queue registration")
    print("PASS: Customer status")
    print("PASS: Public queue")
    print("PASS: Staff queue")
    print("PASS: Call next customer")
    print("PASS: Finish token")
    print("PASS: Cancel token")
    print("PASS: Customer messages")
    print("PASS: Customer confirmation")
    print("PASS: Closed venue protection")
    print("PASS: Invalid venue handling")

    return True


def main():
    old_db = os.environ.get("QS_DB")
    old_secret = os.environ.get("QS_AUTH_SECRET")

    temporary_directory = tempfile.TemporaryDirectory(
        prefix="queuesense_flow_"
    )

    os.environ["QS_DB"] = str(
        Path(temporary_directory.name) / "queue_test.db"
    )

    os.environ["QS_AUTH_SECRET"] = (
        "queuesense_isolated_test_secret_"
        "never_use_in_production_2026"
    )

    try:
        run()
        print("\nQUEUE FLOW TESTS PASSED")

    except Exception:
        traceback.print_exc()
        print("\nQUEUE FLOW TESTS FAILED")
        raise

    finally:
        if old_db is None:
            os.environ.pop("QS_DB", None)
        else:
            os.environ["QS_DB"] = old_db

        if old_secret is None:
            os.environ.pop("QS_AUTH_SECRET", None)
        else:
            os.environ["QS_AUTH_SECRET"] = old_secret

        temporary_directory.cleanup()


if __name__ == "__main__":
    main()
