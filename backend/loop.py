import asyncio
from datetime import datetime, timezone, timedelta

from db import connect
from services import run_queue_checks


async def alert_loop():
    while True:
        try:
            # Check customer confirmations and no-shows.
            run_queue_checks()

            # Remove completed records only after 24 hours.
            cutoff = (
                datetime.now(timezone.utc)
                - timedelta(hours=24)
            ).isoformat()

            with connect(immediate=True) as c:
                c.execute(
                    """
                    DELETE FROM messages
                    WHERE token_id IN (
                        SELECT id
                        FROM tokens
                        WHERE status IN (
                            'done',
                            'cancelled',
                            'noshow'
                        )
                        AND finished_at < ?
                    )
                    """,
                    (cutoff,)
                )

                c.execute(
                    """
                    DELETE FROM tokens
                    WHERE status IN (
                        'done',
                        'cancelled',
                        'noshow'
                    )
                    AND finished_at < ?
                    """,
                    (cutoff,)
                )

        except Exception as exc:
            print("[QueueSense background loop]", exc)

        await asyncio.sleep(15)