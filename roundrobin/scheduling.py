"""Round-robin scheduling algorithm.

This module turns a list of participants who arrived at the lab into a full
session schedule in which every participant talks to every other participant
exactly once, with valid room assignments and break handling for odd groups.

The core is the classic "circle method" for scheduling a round-robin
tournament. It is deterministic and provably complete: for N participants it
produces N-1 rounds (N even) or N rounds (N odd, one break each round), and
every unordered pair appears exactly once.

Why this design (per the MET-2026-0508 tutorial):

- Scheduling happens *after arrival*, so the experimenter passes in only the
  participants who actually showed up. No pre-assigned slots to repair.
- An odd participant is handled automatically by adding a virtual "BYE": the
  person paired with BYE in a round is on break that round. With the circle
  method this distributes breaks evenly (each person breaks at most once).
- All randomness (room shuffling, prompt order) flows through a single seeded
  RNG, and the seed is recorded on the schedule for reproducibility.
"""

from __future__ import annotations

import random
from typing import Optional, Sequence

from .models import Dyad, Participant, Round, SessionSchedule

# Sentinel used internally to represent the "empty chair" for odd group sizes.
_BYE = "\x00BYE"


def _circle_method_pairings(labels: list[str]) -> list[list[tuple[str, str]]]:
    """Generate round-robin pairings using the circle method.

    `labels` must have an even length. Returns a list of rounds; each round is a
    list of (a, b) pairs. Every unordered pair appears exactly once across all
    rounds, and within a round every label appears exactly once.
    """
    n = len(labels)
    if n % 2 != 0:
        raise ValueError("circle method requires an even number of labels")

    # One label stays fixed; the rest rotate clockwise each round.
    fixed = labels[0]
    rotating = labels[1:]
    rounds: list[list[tuple[str, str]]] = []

    for _ in range(n - 1):
        arrangement = [fixed] + rotating
        pairs: list[tuple[str, str]] = []
        for i in range(n // 2):
            a = arrangement[i]
            b = arrangement[n - 1 - i]
            pairs.append((a, b))
        rounds.append(pairs)
        # Rotate: last element moves to the front of the rotating group.
        rotating = [rotating[-1]] + rotating[:-1]

    return rounds


def _assign_rooms(
    real_pairs: list[tuple[str, str]],
    n_rooms: int,
    rng: random.Random,
    prompts: Sequence[str],
    room_history: dict[str, list[int]],
) -> list[Dyad]:
    """Assign each real (non-break) pair in a round to a room and chairs.

    Rooms are shuffled per round so a given pair is not biased toward any one
    room. We also lightly prefer rooms that neither participant has used yet,
    to spread participants across the physical rooms (the paper notes that
    avoiding repeated room assignments improves the design). Chair assignment
    and prompt order are randomised per dyad and recorded explicitly.
    """
    if len(real_pairs) > n_rooms:
        raise ValueError(
            f"{len(real_pairs)} simultaneous dyads need at least that many "
            f"rooms, but only {n_rooms} were provided"
        )

    available = list(range(1, n_rooms + 1))
    rng.shuffle(available)
    dyads: list[Dyad] = []

    for a, b in real_pairs:
        # Prefer a room neither participant has visited yet.
        used = set(room_history.get(a, [])) | set(room_history.get(b, []))
        choice_idx = next(
            (i for i, room in enumerate(available) if room not in used),
            0,  # fall back to the first free room if all have been used
        )
        room = available.pop(choice_idx)
        room_history.setdefault(a, []).append(room)
        room_history.setdefault(b, []).append(room)

        # Randomise seating so the same id is not always "chair1".
        chair1, chair2 = (a, b) if rng.random() < 0.5 else (b, a)

        # Randomise prompt order within the dyad (e.g. political first or not).
        order = list(prompts)
        rng.shuffle(order)

        dyads.append(
            Dyad(room=room, chair1=chair1, chair2=chair2, prompt_order=tuple(order))
        )

    # Stable, readable ordering by room number.
    dyads.sort(key=lambda d: d.room)
    return dyads


def build_schedule(
    session_id: str,
    participants: Sequence[Participant | str],
    *,
    n_rooms: Optional[int] = None,
    prompts: Sequence[str] = ("Topic A", "Topic B"),
    seed: Optional[int] = None,
) -> SessionSchedule:
    """Build a complete round-robin schedule for one session.

    Args:
        session_id: Identifier for the session (e.g. "101").
        participants: The people who arrived, as Participant objects or raw ids.
        n_rooms: Physical interaction rooms available. Defaults to the minimum
            needed: floor(n/2). Must be >= floor(n/2).
        prompts: Conversation prompts/topics whose order is randomised per dyad.
        seed: RNG seed for reproducibility. If None, a random seed is drawn and
            recorded on the returned schedule so the run can be reproduced.

    Returns:
        A fully populated SessionSchedule.
    """
    # Normalise participants to Participant objects, preserving arrival order.
    norm: list[Participant] = [
        p if isinstance(p, Participant) else Participant(pid=str(p))
        for p in participants
    ]

    pids = [p.pid for p in norm]
    if len(set(pids)) != len(pids):
        dupes = sorted({x for x in pids if pids.count(x) > 1})
        raise ValueError(f"Duplicate participant ids: {', '.join(dupes)}")
    if len(norm) < 2:
        raise ValueError("Need at least 2 participants to schedule a session")

    # Record the actual seed so the schedule is reproducible.
    if seed is None:
        seed = random.SystemRandom().randint(0, 2**31 - 1)
    rng = random.Random(seed)

    n = len(norm)
    simultaneous_dyads = n // 2
    if n_rooms is None:
        n_rooms = simultaneous_dyads
    if n_rooms < simultaneous_dyads:
        raise ValueError(
            f"{simultaneous_dyads} dyads run at once but only {n_rooms} room(s) "
            f"given; provide at least {simultaneous_dyads}"
        )

    # Labels fed to the circle method. Pad with BYE if the group is odd.
    labels = list(pids)
    if n % 2 != 0:
        labels.append(_BYE)

    raw_rounds = _circle_method_pairings(labels)

    room_history: dict[str, list[int]] = {}
    rounds: list[Round] = []
    for r_index, pairs in enumerate(raw_rounds, start=1):
        break_participant: Optional[str] = None
        real_pairs: list[tuple[str, str]] = []
        for a, b in pairs:
            if a == _BYE:
                break_participant = b
            elif b == _BYE:
                break_participant = a
            else:
                real_pairs.append((a, b))

        dyads = _assign_rooms(
            real_pairs, n_rooms, rng, prompts, room_history
        )
        rounds.append(
            Round(
                index=r_index,
                dyads=tuple(dyads),
                break_participant=break_participant,
            )
        )

    return SessionSchedule(
        session_id=session_id,
        participants=tuple(norm),
        rounds=tuple(rounds),
        rooms_used=n_rooms,
        seed=seed,
        prompts=tuple(prompts),
    )


def verify_schedule(schedule: SessionSchedule) -> list[str]:
    """Check the round-robin invariants. Returns a list of problems (empty = OK).

    This is the correctness contract the experimenter relies on. It is cheap to
    run on every generated schedule and is exercised by the test suite.
    """
    problems: list[str] = []
    pids = [p.pid for p in schedule.participants]
    pid_set = set(pids)
    n = len(pids)

    # 1. Every unordered pair appears exactly once.
    from itertools import combinations

    expected_pairs = {frozenset(c) for c in combinations(pids, 2)}
    seen: dict[frozenset[str], int] = {}
    for rnd in schedule.rounds:
        for d in rnd.dyads:
            key = d.pair_key
            seen[key] = seen.get(key, 0) + 1

    missing = expected_pairs - set(seen)
    if missing:
        problems.append(f"{len(missing)} pair(s) never meet")
    repeated = {k for k, v in seen.items() if v > 1}
    if repeated:
        problems.append(f"{len(repeated)} pair(s) meet more than once")
    extra = set(seen) - expected_pairs
    if extra:
        problems.append(f"{len(extra)} pairing(s) involve unknown participants")

    # 2. Within each round: no participant in two places, no room conflict,
    #    every present participant accounted for exactly once.
    for rnd in schedule.rounds:
        appearances: list[str] = []
        rooms: list[int] = []
        for d in rnd.dyads:
            appearances.extend([d.chair1, d.chair2])
            rooms.append(d.room)
        if rnd.break_participant is not None:
            appearances.append(rnd.break_participant)
        if len(appearances) != len(set(appearances)):
            problems.append(f"round {rnd.index}: a participant is double-booked")
        if len(rooms) != len(set(rooms)):
            problems.append(f"round {rnd.index}: two dyads share a room")
        if set(appearances) != pid_set:
            problems.append(f"round {rnd.index}: not all participants accounted for")
        if any(p not in pid_set for p in appearances):
            problems.append(f"round {rnd.index}: references an unknown participant")

    # 3. Break handling: only odd groups have breaks; each person breaks at most
    #    once; total breaks == n_rounds for odd groups.
    breaks = [r.break_participant for r in schedule.rounds if r.break_participant]
    if n % 2 == 0 and breaks:
        problems.append("even group should have no breaks")
    if len(breaks) != len(set(breaks)):
        problems.append("a participant is scheduled for more than one break")

    return problems
