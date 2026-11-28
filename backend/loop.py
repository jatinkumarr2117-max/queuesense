
import asyncio
from datetime import datetime

import services as s
from db import connect

INTERVAL_SECONDS = 15
GRACE_SECONDS = 120
LEAVE_BUFFER_MIN = 5


def tick():
    with connect() as c:
        venue_ids = [r['id'] for r in c.execute('SELECT id FROM venues')]

    for vid in venue_ids:
        v, waiting = s.venue_and_waiting(vid)
        share = s.priority_share(waiting)

        for pos, t in enumerate(waiting):
            est = s.estimate(v, pos, share)['minutes']

            # 1. Leave-now alert
            if not t['alerted_leave'] and est <= t['travel_min'] + LEAVE_BUFFER_MIN:
                s.add_message(
                    t['id'],
                    'Leave now! Your turn is in about {} min and travel takes {} min.'.format(
                        round(est), t['travel_min']),
                    'leave'
                )
                s.set_flags(t['id'], alerted_leave=1)

            # 2. No-show: no reply within the grace time
            if t['asked_still'] == 1 and t['asked_at']:
                waited = (
                    datetime.now()
                    - datetime.fromisoformat(t['asked_at'])
                ).total_seconds()

                if waited > GRACE_SECONDS:
                    try:
                        s.mark_noshow(t['id'])
                        s.add_message(
                            t['id'],
                            'No reply received, so your token was skipped.',
                            'noshow'
                        )
                    except s.QueueError:
                        pass
                    continue

            # 3. Ask "Still coming?" when the turn is close
            if t['asked_still'] == 0 and pos <= 1:
                s.add_message(
                    t['id'],
                    'Still coming? Your turn is very close. Please confirm within 2 minutes.',
                    'ask'
                )
                s.set_flags(
                    t['id'],
                    asked_still=1,
                    asked_at=s.now()
                )


async def alert_loop():
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception as e:
            print('[loop] error:', e)

        await asyncio.sleep(INTERVAL_SECONDS)
