# Round-Robin Session Scheduler

The **Session Generator** for in-person round-robin social-interaction studies,
rebuilt for the Niedenthal Emotions Lab from the MET-2026-0508 tutorial
("Collecting Natural Social Behaviour in the Lab: A Tutorial in Efficient Round
Robin Design").

You type in the participants who arrived; it produces a complete, verified
schedule in which **every participant talks to every other participant exactly
once**, with rooms, chairs, breaks for odd groups, and the data files the
downstream pipeline needs.

---

## Why this exists

Running a round-robin session by hand is error-prone: you must move people
through rooms round-by-round so every pair meets once, never repeat a pairing,
never double-book a room, and handle an odd person with a coordinated "break."
This tool does that coordination *after arrival*, so no-shows never break a
pre-built template.

For 7 participants it reproduces the paper's design exactly: 7 rounds, 3
simultaneous dyads per round, one break per round, every person breaks once.

---

## Quick start

```powershell
cd scheduler
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 1) Web dashboard (recommended for session day)
python app.py
# open http://127.0.0.1:5000

# 2) Command line
python -m roundrobin.cli --session 101 --ids 101 102 103 104 105 106 107 `
    --rooms 3 --prompts "Political" "Non-political" --out .\output
```

The core algorithm has **no dependencies** — only the web dashboard needs Flask.

---

## What it produces

For each session, under `output/session_<id>/`:

| File | Purpose |
|------|---------|
| `session_<id>_master.csv` | One row per participant per round — the single source of truth, joinable against questionnaire exports on (session, round, participant). |
| `room_controllers/room_<r>_session_<id>.json` | Per-room schedule for the Room Controller: who sits chair 1/chair 2 each round, prompt order, and the next location to show each participant. |
| `schedule.json` | The full schedule as JSON. |

The web dashboard also shows a **session board** (rounds × rooms) to follow
during the session and a **per-participant itinerary** to answer "where do I go
next?" without experimenter guesswork.

---

## Correctness

The round-robin invariants are enforced and tested:

- every unordered pair meets exactly **once**;
- within a round, no participant is double-booked and no room is shared;
- odd groups: exactly one break per round, each person breaks at most once;
- all randomness (room/chair/prompt order) flows through one **seeded** RNG, and
  the seed is recorded on every schedule and in the master CSV for
  reproducibility.

```powershell
python -m unittest discover -s tests -v
```

`verify_schedule()` runs these checks on every generated schedule; the dashboard
shows a green ✓ or lists any problems.

---

## How it maps to the lab

- **Master CSV** is designed to merge with the questionnaire data the same way
  the paper links Qualtrics exports — keyed on session/round/participant/partner.
- **Room controller files** are the input a participant-facing Room Controller
  (timing, prompts, QR codes) would load. A controller app is the natural next
  step (see `../artifacts/2026-06-07-build-plan.md`).
- IDs accept an optional colour code (`101:B`) matching the paper's colour-coded
  participant tracking.

## Project layout

```
scheduler/
├── roundrobin/
│   ├── models.py        # Participant, Dyad, Round, SessionSchedule
│   ├── scheduling.py    # circle-method algorithm + verify_schedule
│   ├── io.py            # master CSV, room files, itinerary
│   └── cli.py           # command-line entry point
├── app.py               # Flask experimenter dashboard
├── templates/ static/   # dashboard UI
└── tests/               # unittest suite (no pytest needed)
```
