
import os
import tempfile
from datetime import datetime, timedelta


def expect_queue_error(action, expected_status):
    try:
        action()
    except Exception as exc:
        import services as s

        assert isinstance(exc, s.QueueError), (
            f"Expected QueueError, got {type(exc).__name__}: {exc}"
        )
        assert exc.status == expected_status, (
            f"Expected status {expected_status}, got {exc.status}"
        )
    else:
        raise AssertionError("Expected an error, but no error occurred")


def main():
    # Use a separate temporary database for testing.
    with tempfile.TemporaryDirectory() as temp_dir:
        test_db = os.path.join(temp_dir, "test_queue.db")
        os.environ["QS_DB"] = test_db

        import db
        import services as s
        import loop

        # 1. Initialize database and demo venues.
        db.init()
        db.seed()

        venues = s.list_venues()
        assert len(venues) == 3
        print("PASS: Database initialization and venue seeding")

        # 2. Test joining the queue.
        regular = s.join(
            "clinic-raman",
            "Rahul",
            "9990002222",
            False,
            15
        )

        priority = s.join(
            "clinic-raman",
            "Asha",
            "9990003333",
            True,
            10
        )

        assert regular["status"] == "waiting"
        assert priority["status"] == "waiting"
        print("PASS: People can join the queue")

        # 3. Test duplicate active phone prevention.
        expect_queue_error(
            lambda: s.join(
                "clinic-raman",
                "Rahul",
                "9990002222"
            ),
            409
        )
        print("PASS: Duplicate active phone numbers are rejected")

        # 4. Test priority ordering.
        waiting = s.waiting("clinic-raman")
        assert waiting[0]["id"] == priority["id"]
        print("PASS: Priority customers are placed first")

        # 5. Test calling the next person.
        called = s.call_next("clinic-raman")
        assert called["id"] == priority["id"]
        assert s.status(priority["id"])["status"] == "serving"
        print("PASS: Next person is called correctly")

        # 6. Test cancellation ownership.
        expect_queue_error(
            lambda: s.cancel(regular["id"], "wrong-phone"),
            403
        )

        # The correct phone number should be allowed to cancel.
        result = s.cancel(regular["id"], "9990002222")
        assert result["ok"] is True
        assert s.status(regular["id"])["status"] == "cancelled"
        print("PASS: Cancellation ownership is enforced")

        # 7. Test no-show alert handling.
        no_show = s.join(
            "lab-sharma",
            "Meena",
            "9990004444"
        )

        old_time = (
            datetime.now() - timedelta(minutes=3)
        ).isoformat(timespec="seconds")

        s.set_flags(
            no_show["id"],
            asked_still=1,
            asked_at=old_time
        )

        loop.tick()

        assert s.status(no_show["id"])["status"] == "noshow"

        messages = s.get_messages(no_show["id"])
        assert any(m["kind"] == "noshow" for m in messages)
        print("PASS: No-show alert handling")

        # 8. Test paused venue.
        s.set_venue_status("aadhaar-ward5", "paused")

        expect_queue_error(
            lambda: s.join(
                "aadhaar-ward5",
                "Test Person",
                "9990005555"
            ),
            409
        )
        print("PASS: Paused venues reject new customers")

        print("\nALL TESTS PASSED")


if __name__ == "__main__":
    main()
