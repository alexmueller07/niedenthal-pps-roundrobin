"""Output writers for a computed session schedule.

Three artefacts are produced, mirroring the paper's "Session Generator":

1. master CSV   - one row per (round, dyad-member): the single source of truth
                  that downstream data-management code reads.
2. room files   - one JSON per room: the per-room sequence the Room Controller
                  uses to time the session and present prompts/QR codes.
3. next-location lookup - what each participant should be told after each round
                  ("go to Room 2, Chair 1") so they can self-direct.

All paths are handled with pathlib (per lab tech strategy).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Optional

from .models import SessionSchedule

MASTER_HEADER = [
    "session_id",
    "round",
    "room",
    "chair",
    "participant_id",
    "partner_id",
    "on_break",
    "prompt_order",
    "color",
    "seed",
]


def _color_lookup(schedule: SessionSchedule) -> dict[str, Optional[str]]:
    return {p.pid: p.color for p in schedule.participants}


def write_master_csv(schedule: SessionSchedule, path: Path) -> Path:
    """Write the flat master file: one row per participant per round.

    A row exists for every participant in every round, including the person on
    break (partner_id empty, on_break=1). This makes the file directly joinable
    against questionnaire exports keyed on (session, round, participant).
    """
    path = Path(path)
    colors = _color_lookup(schedule)
    rows: list[dict[str, object]] = []

    for rnd in schedule.rounds:
        for d in rnd.dyads:
            rows.append(
                {
                    "session_id": schedule.session_id,
                    "round": rnd.index,
                    "room": d.room,
                    "chair": 1,
                    "participant_id": d.chair1,
                    "partner_id": d.chair2,
                    "on_break": 0,
                    "prompt_order": "|".join(d.prompt_order),
                    "color": colors.get(d.chair1) or "",
                    "seed": schedule.seed,
                }
            )
            rows.append(
                {
                    "session_id": schedule.session_id,
                    "round": rnd.index,
                    "room": d.room,
                    "chair": 2,
                    "participant_id": d.chair2,
                    "partner_id": d.chair1,
                    "on_break": 0,
                    "prompt_order": "|".join(d.prompt_order),
                    "color": colors.get(d.chair2) or "",
                    "seed": schedule.seed,
                }
            )
        if rnd.break_participant is not None:
            rows.append(
                {
                    "session_id": schedule.session_id,
                    "round": rnd.index,
                    "room": "",
                    "chair": "",
                    "participant_id": rnd.break_participant,
                    "partner_id": "",
                    "on_break": 1,
                    "prompt_order": "",
                    "color": colors.get(rnd.break_participant) or "",
                    "seed": schedule.seed,
                }
            )

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MASTER_HEADER)
        writer.writeheader()
        writer.writerows(rows)
    return path


def next_location_map(schedule: SessionSchedule) -> dict[str, list[dict]]:
    """For each participant, the room/chair (or break) they have each round.

    Used both by the visualization and to tell participants where to go next.
    """
    result: dict[str, list[dict]] = {p.pid: [] for p in schedule.participants}
    for rnd in schedule.rounds:
        located: set[str] = set()
        for d in rnd.dyads:
            result[d.chair1].append(
                {"round": rnd.index, "room": d.room, "chair": 1, "partner": d.chair2}
            )
            result[d.chair2].append(
                {"round": rnd.index, "room": d.room, "chair": 2, "partner": d.chair1}
            )
            located.update({d.chair1, d.chair2})
        if rnd.break_participant is not None:
            result[rnd.break_participant].append(
                {"round": rnd.index, "room": None, "chair": None, "partner": None}
            )
            located.add(rnd.break_participant)
    return result


def write_room_controller_files(schedule: SessionSchedule, out_dir: Path) -> list[Path]:
    """Write one JSON per room with that room's round-by-round schedule.

    Each room file is what a Room Controller program loads: for every round it
    knows which two participants sit in chair 1 and chair 2, the prompt order,
    and the next location to display to each participant when the round ends.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nxt = next_location_map(schedule)

    # Group dyads by room across rounds.
    by_room: dict[int, list[dict]] = {r: [] for r in range(1, schedule.rooms_used + 1)}
    for rnd in schedule.rounds:
        for d in rnd.dyads:
            # Where does each participant go after this round?
            def after(pid: str) -> Optional[dict]:
                seq = nxt[pid]
                for i, loc in enumerate(seq):
                    if loc["round"] == rnd.index and i + 1 < len(seq):
                        return seq[i + 1]
                return None

            by_room[d.room].append(
                {
                    "round": rnd.index,
                    "chair1": d.chair1,
                    "chair2": d.chair2,
                    "prompt_order": list(d.prompt_order),
                    "next_chair1": after(d.chair1),
                    "next_chair2": after(d.chair2),
                }
            )

    written: list[Path] = []
    for room, schedule_rows in by_room.items():
        payload = {
            "session_id": schedule.session_id,
            "room": room,
            "seed": schedule.seed,
            "prompts": list(schedule.prompts),
            "rounds": sorted(schedule_rows, key=lambda x: x["round"]),
        }
        p = out_dir / f"room_{room}_session_{schedule.session_id}.json"
        p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        written.append(p)
    return written


def write_schedule_json(schedule: SessionSchedule, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(schedule.to_dict(), indent=2), encoding="utf-8")
    return path


def write_all(schedule: SessionSchedule, out_dir: Path) -> dict[str, object]:
    """Write the full output bundle for a session into `out_dir`."""
    out_dir = Path(out_dir)
    session_dir = out_dir / f"session_{schedule.session_id}"
    session_dir.mkdir(parents=True, exist_ok=True)

    master = write_master_csv(schedule, session_dir / f"session_{schedule.session_id}_master.csv")
    rooms = write_room_controller_files(schedule, session_dir / "room_controllers")
    sched_json = write_schedule_json(schedule, session_dir / "schedule.json")

    return {
        "session_dir": session_dir,
        "master_csv": master,
        "schedule_json": sched_json,
        "room_files": rooms,
    }
