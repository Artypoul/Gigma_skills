"""Teaching fixture: deterministic interleaving and a lost response after commit.

This is not a product test adapter. Standard library only, no network or disk writes.
The separate contract test owns the oracle and deliberately exercises broken variants.
"""
from collections import defaultdict, deque
from random import Random

ACTORS = ("tenant-a", "tenant-b")
ACTIONS = ("submit_lost", "retry", "read")


def schedule(seed):
    """Preserve each actor's causal order while varying interleaving."""
    rng = Random(seed)
    pending = {actor: deque(ACTIONS) for actor in ACTORS}
    events = []
    while pending:
        actor = rng.choice(sorted(pending))
        action = pending[actor].popleft()
        events.append((actor, action))
        if not pending[actor]:
            del pending[actor]
    return tuple(events)


def run(events, *, defect=None):
    """Replay explicit events; the model deliberately supports three negative controls."""
    if defect not in (None, "global_key", "duplicate_retry", "foreign_read"):
        raise ValueError("unknown control")
    store = {}
    writes = defaultdict(list)
    responses = []
    triggered = []
    for actor, action in events:
        key = "shared-key" if defect == "global_key" else (actor, "shared-key")
        if action in ("submit_lost", "retry"):
            if key not in store or (defect == "duplicate_retry" and action == "retry"):
                value = f"{actor}:order:{len(writes[actor]) + 1}"
                writes[actor].append(value)
                store[key] = value
            if action == "submit_lost":
                triggered.append((actor, "after_commit"))
                responses.append((actor, action, None))
            else:
                responses.append((actor, action, store[key]))
        elif action == "read":
            values = tuple(writes[actor])
            if defect == "foreign_read":
                values = tuple(value for group in writes.values() for value in group)
            responses.append((actor, action, values))
        else:
            raise ValueError("unknown action")
    return {
        "events": tuple(events),
        "triggered": tuple(triggered),
        "writes": {actor: tuple(values) for actor, values in writes.items()},
        "responses": tuple(responses),
    }
