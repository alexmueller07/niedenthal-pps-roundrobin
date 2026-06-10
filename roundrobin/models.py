"""Data models for round-robin session scheduling.

These dataclasses describe a single in-person round-robin session: who is
present, how they are paired across rounds, and where each pairing happens.

The vocabulary follows the MET-2026-0508 tutorial paper:

- A *session* is one group of participants who all arrive at the lab together.
- A *round* is one block of simultaneous conversations.
- A *dyad* is a single pair of participants talking in one room during one round.
- A participant on *break* sits out a round (only happens with an odd group).

Every participant talks to every other participant exactly once across the
rounds (that is the defining property of a round robin).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass(frozen=True)
class Participant:
    """A single person attending the session.

    `pid` is the participant ID the experimenter types in (e.g. "101").
    `color` is the optional colour code from the paper's design ("B" = blue,
    "K" = black, ...) used to label the participant's home computer and QR codes.
    """

    pid: str
    color: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.pid or not str(self.pid).strip():
            raise ValueError("Participant id must be a non-empty string")


@dataclass(frozen=True)
class Dyad:
    """One pairing in one room for one round.

    `chair1`/`chair2` are the two participants. The chair labels matter for the
    room controller (which seat each person takes) and for video-file naming,
    so they are kept stable and explicit rather than implied by ordering.
    """

    room: int
    chair1: str
    chair2: str
    # Prompt order for this dyad. The paper randomises which topic (e.g.
    # political / non-political) is discussed first, within each dyad.
    prompt_order: tuple[str, ...] = field(default_factory=tuple)

    @property
    def pair_key(self) -> frozenset[str]:
        """Unordered identity of the pair, used to verify no repeats."""
        return frozenset((self.chair1, self.chair2))


@dataclass(frozen=True)
class Round:
    """One round of simultaneous conversations."""

    index: int  # 1-based round number
    dyads: tuple[Dyad, ...]
    break_participant: Optional[str] = None  # set only for odd group sizes

    def participants(self) -> set[str]:
        present: set[str] = set()
        for d in self.dyads:
            present.add(d.chair1)
            present.add(d.chair2)
        if self.break_participant is not None:
            present.add(self.break_participant)
        return present


@dataclass(frozen=True)
class SessionSchedule:
    """The full computed schedule for one session."""

    session_id: str
    participants: tuple[Participant, ...]
    rounds: tuple[Round, ...]
    rooms_used: int
    seed: int  # the RNG seed actually used (logged for reproducibility)
    prompts: tuple[str, ...] = field(default_factory=tuple)

    @property
    def n_participants(self) -> int:
        return len(self.participants)

    @property
    def n_rounds(self) -> int:
        return len(self.rounds)

    def to_dict(self) -> dict:
        """JSON-serialisable view of the whole schedule."""
        return {
            "session_id": self.session_id,
            "n_participants": self.n_participants,
            "n_rounds": self.n_rounds,
            "rooms_used": self.rooms_used,
            "seed": self.seed,
            "prompts": list(self.prompts),
            "participants": [asdict(p) for p in self.participants],
            "rounds": [
                {
                    "index": r.index,
                    "break_participant": r.break_participant,
                    "dyads": [
                        {
                            "room": d.room,
                            "chair1": d.chair1,
                            "chair2": d.chair2,
                            "prompt_order": list(d.prompt_order),
                        }
                        for d in r.dyads
                    ],
                }
                for r in self.rounds
            ],
        }
