"""Freshness is based on system observations, never inferred publication dates."""

from datetime import datetime, timezone


def job_freshness(card, *, now=None):
    known = card.get('last_read_at') or (card.get('checked_at') if card.get('verification') == 'verified' else None)
    try:
        succeeded = datetime.fromisoformat(known)
        if succeeded.tzinfo is None:
            succeeded = succeeded.replace(tzinfo=timezone.utc)
        age = max(0, ((now or datetime.now(timezone.utc)) - succeeded).days)
    except (TypeError, ValueError):
        age = None
    verification = card.get('verification')
    check = card.get('link_check')
    if verification == 'expired' or check == 'missing':
        state = 'expired' if verification == 'expired' else 'missing'
    elif verification != 'verified' or check == 'unreachable' or age is None:
        state = 'unknown'
    elif age <= 3:
        state = 'fresh'
    elif age <= 7:
        state = 'recheck'
    elif age <= 14:
        state = 'stale'
    else:
        state = 'archived'
    return {'state': state, 'age_days': age, 'first_seen_at': card.get('first_seen_at') or card.get('checked_at'),
            'last_checked_at': card.get('checked_at'), 'last_read_at': known,
            'link_check': check, 'jd_changed': card.get('jd_changed', False)}
