"""Command-line entry point for generating a session schedule.

Example:
    python -m roundrobin.cli --session 101 --ids 101 102 103 104 105 106 107 \\
        --rooms 3 --prompts "Political" "Non-political" --out ./output

This prints a human-readable schedule, verifies the round-robin invariants, and
(unless --no-write) writes the master CSV + per-room controller files.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .scheduling import build_schedule, verify_schedule
from .io import write_all, next_location_map


def _format_schedule(schedule) -> str:
    lines: list[str] = []
    lines.append(
        f"Session {schedule.session_id} | {schedule.n_participants} participants "
        f"| {schedule.n_rounds} rounds | {schedule.rooms_used} rooms | seed={schedule.seed}"
    )
    for rnd in schedule.rounds:
        lines.append(f"\nRound {rnd.index}")
        for d in rnd.dyads:
            prompts = ", ".join(d.prompt_order) if d.prompt_order else "-"
            lines.append(
                f"  Room {d.room}: {d.chair1} (chair 1)  <->  {d.chair2} (chair 2)"
                f"   prompts: {prompts}"
            )
        if rnd.break_participant is not None:
            lines.append(f"  Break: {rnd.break_participant}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Round-robin session scheduler")
    parser.add_argument("--session", required=True, help="Session id, e.g. 101")
    parser.add_argument(
        "--ids", nargs="+", required=True, help="Participant ids who arrived"
    )
    parser.add_argument(
        "--rooms", type=int, default=None, help="Rooms available (default floor(n/2))"
    )
    parser.add_argument(
        "--prompts",
        nargs="+",
        default=["Topic A", "Topic B"],
        help="Conversation prompts whose order is randomised per dyad",
    )
    parser.add_argument(
        "--seed", type=int, default=None, help="RNG seed (recorded for reproducibility)"
    )
    parser.add_argument(
        "--out", default="./output", help="Output directory for generated files"
    )
    parser.add_argument(
        "--no-write", action="store_true", help="Print only; do not write files"
    )
    args = parser.parse_args(argv)

    schedule = build_schedule(
        session_id=args.session,
        participants=args.ids,
        n_rooms=args.rooms,
        prompts=args.prompts,
        seed=args.seed,
    )

    print(_format_schedule(schedule))

    problems = verify_schedule(schedule)
    if problems:
        print("\nSCHEDULE INVALID:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("\nSchedule verified: every pair meets exactly once, no conflicts.")

    if not args.no_write:
        out = write_all(schedule, Path(args.out))
        print(f"\nWrote files to {out['session_dir']}")
        print(f"  master CSV : {out['master_csv']}")
        print(f"  room files : {len(out['room_files'])} JSON file(s)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
