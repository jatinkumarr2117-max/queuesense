import asyncio

from services import run_queue_checks


async def alert_loop():
    while True:
        try:
            # Check customer confirmations and no-shows.
            run_queue_checks()

            # Patient, clinical assessment, and audit retention is deliberately
            # operator-managed. Do not automatically delete token rows here:
            # clinical assessments and audit records reference those tokens,
            # and an unattended cleanup would break the longitudinal record.
        except Exception as exc:
            print("[QueueSense background loop]", exc)

        await asyncio.sleep(15)
