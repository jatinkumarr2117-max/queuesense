
import os
import random
import uuid
from datetime import datetime

import joblib
import pandas as pd

from db import connect

# MUST match Part 1's train.py: same names, same order.
FEATURES = ['hour', 'weekday', 'queue_length', 'counters',
            'priority_share', 'recent_service']

MODEL_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), '..', 'ml', 'model.joblib'
)

EWMA_ALPHA = 0.3
MIN_SERVICE = 2.0
MAX_SERVICE = 60.0

NAMES = [
    'Ramesh', 'Sunita', 'Abdul', 'Meena',
    'Gopal', 'Lakshmi', 'Imran', 'Kavita'
]

_model = None
_model_tried = False


class QueueError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def now():
    return datetime.now().isoformat(timespec='seconds')


def load_model():
    global _model, _model_tried

    if not _model_tried:
        _model_tried = True

        try:
            _model = joblib.load(MODEL_PATH)
            print('[model] loaded ML model')
        except Exception as e:
            print('[model] not loaded, using formula:', e)

    return _model


# ---------- helpers ----------

def get_venue(c, venue_id):
    row = c.execute(
        'SELECT * FROM venues WHERE id=?',
        (venue_id,)
    ).fetchone()

    if not row:
        raise QueueError('Venue not found', 404)

    return dict(row)


def get_waiting(c, venue_id):
    rows = c.execute(
        "SELECT * FROM tokens WHERE venue_id=? AND status='waiting' "
        'ORDER BY priority DESC, number ASC',
        (venue_id,)
    ).fetchall()

    return [dict(r) for r in rows]


def venue_and_waiting(venue_id):
    with connect() as c:
        return get_venue(c, venue_id), get_waiting(c, venue_id)


def priority_share(waiting):
    if not waiting:
        return 0.0

    return sum(t['priority'] for t in waiting) / len(waiting)


def estimate(v, ahead, share):
    """Wait in minutes for someone with `ahead` people in front."""

    baseline = ahead * v['avg_service'] / max(v['counters'], 1)
    baseline = round(baseline + v['delay_min'], 1)

    ml = None
    model = load_model()

    if model is not None:
        try:
            t = datetime.now()

            row = pd.DataFrame(
                [[
                    t.hour,
                    t.weekday(),
                    ahead,
                    v['counters'],
                    share,
                    v['avg_service']
                ]],
                columns=FEATURES
            )

            ml = round(
                max(0.0, float(model.predict(row)[0])) + v['delay_min'],
                1
            )

        except Exception as e:
            print('[model] predict failed, using formula:', e)

    if ml is not None:
        return {
            'minutes': ml,
            'source': 'ml',
            'ml': ml,
            'baseline': baseline
        }

    return {
        'minutes': baseline,
        'source': 'formula',
        'ml': None,
        'baseline': baseline
    }


def add_message(token_id, text, kind='info'):
    with connect() as c:
        t = c.execute(
            'SELECT venue_id FROM tokens WHERE id=?',
            (token_id,)
        ).fetchone()

        c.execute(
            'INSERT INTO messages '
            '(token_id, venue_id, text, kind, created_at) '
            'VALUES (?,?,?,?,?)',
            (
                token_id,
                t['venue_id'] if t else None,
                text,
                kind,
                now()
            )
        )


def get_messages(token_id, after=0):
    with connect() as c:
        rows = c.execute(
            'SELECT id, text, kind, created_at FROM messages '
            'WHERE token_id=? AND id>? ORDER BY id',
            (token_id, after)
        ).fetchall()

    return [dict(r) for r in rows]


def set_flags(token_id, **fields):
    allowed = {'alerted_leave', 'asked_still', 'asked_at'}

    for k in fields:
        if k not in allowed:
            raise ValueError('field not allowed: ' + k)

    if not fields:
        return

    sets = ', '.join(k + '=?' for k in fields)

    with connect() as c:
        c.execute(
            'UPDATE tokens SET ' + sets + ' WHERE id=?',
            list(fields.values()) + [token_id]
        )


# ---------- venues ----------

def list_venues():
    with connect() as c:
        return [
            dict(r)
            for r in c.execute('SELECT * FROM venues ORDER BY name')
        ]


def register_venue(name, kind='clinic', counters=1, avg_service=8.0):
    name = (name or '').strip()

    if not name:
        raise QueueError('Venue name is required')

    slug = ''.join(
        ch for ch in name.lower() if ch.isalnum()
    )[:12] or 'venue'

    vid = slug + '-' + uuid.uuid4().hex[:4]

    counters = max(1, min(int(counters), 20))
    avg_service = max(1.0, min(float(avg_service), 60.0))

    with connect() as c:
        c.execute(
            'INSERT INTO venues '
            '(id, name, kind, counters, avg_service) '
            'VALUES (?,?,?,?,?)',
            (vid, name[:80], kind, counters, avg_service)
        )

    return {'id': vid, 'name': name}


def set_venue_status(venue_id, status):
    if status not in ('open', 'paused', 'closed'):
        raise QueueError('status must be open, paused or closed')

    with connect() as c:
        get_venue(c, venue_id)

        c.execute(
            'UPDATE venues SET status=? WHERE id=?',
            (status, venue_id)
        )


def set_notice(venue_id, text):
    with connect() as c:
        get_venue(c, venue_id)

        c.execute(
            'UPDATE venues SET notice=? WHERE id=?',
            ((text or '')[:200], venue_id)
        )


def set_delay(venue_id, minutes):
    minutes = max(0.0, min(float(minutes), 240.0))

    with connect() as c:
        get_venue(c, venue_id)

        c.execute(
            'UPDATE venues SET delay_min=? WHERE id=?',
            (minutes, venue_id)
        )


# ---------- tokens ----------

def join(venue_id, name, phone, priority=False, travel_min=15):
    name = (name or '').strip()[:60] or 'Guest'
    phone = (phone or '').strip()

    if not phone:
        raise QueueError('Phone number is required')

    travel_min = max(0, min(int(travel_min), 240))

    with connect() as c:
        v = get_venue(c, venue_id)

        if v['status'] != 'open':
            raise QueueError(
                'This venue is ' + v['status'] + ' right now',
                409
            )

        dup = c.execute(
            "SELECT id FROM tokens WHERE venue_id=? AND phone=? "
            "AND status IN ('waiting','serving')",
            (venue_id, phone)
        ).fetchone()

        if dup:
            raise QueueError(
                'You already have an active token here',
                409
            )

        number = c.execute(
            'SELECT COALESCE(MAX(number), 0) '
            'FROM tokens WHERE venue_id=?',
            (venue_id,)
        ).fetchone()[0] + 1

        cur = c.execute(
            'INSERT INTO tokens '
            '(venue_id, number, name, phone, priority, travel_min, joined_at) '
            'VALUES (?,?,?,?,?,?,?)',
            (
                venue_id,
                number,
                name,
                phone,
                1 if priority else 0,
                travel_min,
                now()
            )
        )

        token_id = cur.lastrowid

    info = status(token_id)

    add_message(
        token_id,
        'Token {} at {}. {} ahead of you, about {} min wait.'.format(
            info['number'],
            info['venue_name'],
            info['ahead'],
            round(info['eta_minutes'])
        ),
        'joined'
    )

    return info


def status(token_id):
    with connect() as c:
        row = c.execute(
            'SELECT * FROM tokens WHERE id=?',
            (token_id,)
        ).fetchone()

        if not row:
            raise QueueError('Token not found', 404)

        t = dict(row)
        v = get_venue(c, t['venue_id'])
        waiting = get_waiting(c, t['venue_id'])

        serving = c.execute(
            "SELECT number FROM tokens WHERE venue_id=? "
            "AND status='serving' "
            'ORDER BY called_at DESC LIMIT 1',
            (t['venue_id'],)
        ).fetchone()

    t['venue_name'] = v['name']
    t['venue_status'] = v['status']
    t['notice'] = v['notice']
    t['now_serving'] = serving['number'] if serving else None

    t['ahead'] = None
    t['eta_minutes'] = None
    t['eta_source'] = None
    t['leave_in_minutes'] = None

    if t['status'] == 'waiting':
        ids = [w['id'] for w in waiting]
        ahead = ids.index(t['id'])

        est = estimate(v, ahead, priority_share(waiting))

        t['ahead'] = ahead
        t['eta_minutes'] = est['minutes']
        t['eta_source'] = est['source']

        t['leave_in_minutes'] = max(
            0,
            round(est['minutes'] - t['travel_min'] - 5)
        )

    return t


def my_token(phone):
    """Latest active token for this phone number, or None."""

    with connect() as c:
        row = c.execute(
            "SELECT id FROM tokens WHERE phone=? "
            "AND status IN ('waiting','serving') "
            'ORDER BY id DESC LIMIT 1',
            ((phone or '').strip(),)
        ).fetchone()

    return status(row['id']) if row else None


def cancel(token_id, phone=None):
    with connect() as c:
        row = c.execute(
            'SELECT * FROM tokens WHERE id=?',
            (token_id,)
        ).fetchone()

        if not row:
            raise QueueError('Token not found', 404)

        if phone is not None and row['phone'] != phone.strip():
            raise QueueError('This token does not belong to you', 403)

        if row['status'] != 'waiting':
            raise QueueError(
                'Only a waiting token can be cancelled',
                409
            )

        c.execute(
            "UPDATE tokens SET status='cancelled', finished_at=? "
            'WHERE id=?',
            (now(), token_id)
        )

    add_message(
        token_id,
        'Your token has been cancelled.',
        'cancelled'
    )

    return {'ok': True}


def mark_noshow(token_id):
    with connect() as c:
        row = c.execute(
            'SELECT status FROM tokens WHERE id=?',
            (token_id,)
        ).fetchone()

        if not row:
            raise QueueError('Token not found', 404)

        if row['status'] != 'waiting':
            raise QueueError(
                'Only a waiting token can be a no-show',
                409
            )

        c.execute(
            "UPDATE tokens SET status='noshow', finished_at=? "
            'WHERE id=?',
            (now(), token_id)
        )

    return {'ok': True}


def confirm(token_id):
    """Person answered 'yes, I'm coming'."""

    set_flags(token_id, asked_still=2)

    add_message(
        token_id,
        'Thanks, we have kept your place.',
        'info'
    )

    return {'ok': True}


def call_next(venue_id):
    """Finish whoever is being served, learn from it, call the next person."""

    nxt = None

    with connect() as c:
        v = get_venue(c, venue_id)
        t_now = now()
        avg = v['avg_service']

        for s in c.execute(
            "SELECT * FROM tokens WHERE venue_id=? AND status='serving'",
            (venue_id,)
        ).fetchall():

            mins = (
                datetime.fromisoformat(t_now)
                - datetime.fromisoformat(s['called_at'])
            ).total_seconds() / 60

            mins = min(max(mins, MIN_SERVICE), MAX_SERVICE)
            avg = EWMA_ALPHA * mins + (1 - EWMA_ALPHA) * avg

        c.execute(
            "UPDATE tokens SET status='done', finished_at=? "
            "WHERE venue_id=? AND status='serving'",
            (t_now, venue_id)
        )

        c.execute(
            'UPDATE venues SET avg_service=? WHERE id=?',
            (round(avg, 2), venue_id)
        )

        waiting = get_waiting(c, venue_id)

        if waiting:
            nxt = waiting[0]

            c.execute(
                "UPDATE tokens SET status='serving', called_at=? "
                'WHERE id=?',
                (t_now, nxt['id'])
            )

    if nxt:
        add_message(
            nxt['id'],
            'It is your turn now. Please go to the counter.',
            'turn'
        )

        return {
            'id': nxt['id'],
            'number': nxt['number'],
            'name': nxt['name']
        }

    return None


def queue_view(venue_id):
    with connect() as c:
        v = get_venue(c, venue_id)
        waiting = get_waiting(c, venue_id)

        serving = [
            dict(r)
            for r in c.execute(
                "SELECT * FROM tokens WHERE venue_id=? "
                "AND status='serving' ORDER BY called_at",
                (venue_id,)
            )
        ]

        counts = {
            r['status']: r['n']
            for r in c.execute(
                'SELECT status, COUNT(*) AS n '
                'FROM tokens WHERE venue_id=? GROUP BY status',
                (venue_id,)
            )
        }

    share = priority_share(waiting)

    for pos, t in enumerate(waiting):
        t['ahead'] = pos
        t['eta_minutes'] = estimate(v, pos, share)['minutes']

    return {
        'venue': v,
        'serving': serving,
        'waiting': waiting,
        'counts': counts,
        'new_joiner': estimate(v, len(waiting), share)
    }


def eta_detail(venue_id, ahead=None):
    """ML vs baseline for the demo comparison panel."""

    v, waiting = venue_and_waiting(venue_id)

    if ahead is None:
        ahead = len(waiting)

    est = estimate(v, ahead, priority_share(waiting))
    est['ahead'] = ahead

    return est


def eta_for(venue_id, ahead=None):
    """Just the minutes (used by the agent)."""

    return eta_detail(venue_id, ahead)['minutes']


def waiting(venue_id):
    return venue_and_waiting(venue_id)[1]


def simulate(venue_id, n=3):
    """Fake citizens joining, for demos."""

    made = []

    for _ in range(n):
        try:
            info = join(
                venue_id,
                random.choice(NAMES),
                'sim-' + uuid.uuid4().hex[:8],
                random.random() < 0.2,
                random.choice([10, 15, 20, 30])
            )

            made.append(info['number'])

        except QueueError:
            break

    return made


def reset():
    with connect() as c:
        c.execute('DELETE FROM tokens')
        c.execute('DELETE FROM messages')

        c.execute(
            "UPDATE venues SET status='open', notice='', delay_min=0"
        )

    return {'ok': True}
