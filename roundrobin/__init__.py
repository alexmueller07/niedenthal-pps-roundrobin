"""Round-robin session scheduling for in-person social-interaction studies.

Reverse-engineered and rebuilt from the "Session Generator" described in
MET-2026-0508 ("Collecting Natural Social Behaviour in the Lab: A Tutorial in
Efficient Round Robin Design") for the Niedenthal Emotions Lab, UW-Madison.

Public API:
    build_schedule(...)   -> SessionSchedule
    verify_schedule(...)  -> list[str]   (empty means the schedule is valid)
    write_all(...)        -> dict of output paths
"""

from .models import Dyad, Participant, Round, SessionSchedule
from .scheduling import build_schedule, verify_schedule
from .io import (
    write_all,
    write_master_csv,
    write_room_controller_files,
    write_schedule_json,
    next_location_map,
)

__all__ = [
    "Participant",
    "Dyad",
    "Round",
    "SessionSchedule",
    "build_schedule",
    "verify_schedule",
    "write_all",
    "write_master_csv",
    "write_room_controller_files",
    "write_schedule_json",
    "next_location_map",
]

__version__ = "1.0.0"
