"""Experimenter web dashboard for round-robin session scheduling.

A local Flask app the experimenter opens on session day. They type in the ids of
the participants who actually arrived, click Generate, and get:

- a round-by-round board (rounds x rooms) they keep open during the session,
- a per-participant "where do I go each round" lookup to resolve queries,
- downloadable master CSV + per-room controller files for the data pipeline.

Run:
    cd scheduler
    python app.py
then open http://127.0.0.1:5000

Everything runs locally; no participant data leaves the machine (lab IRB rule).
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from flask import (
    Flask,
    abort,
    render_template,
    request,
    send_file,
)

from roundrobin import (
    Participant,
    build_schedule,
    verify_schedule,
    write_all,
)
from roundrobin.io import next_location_map
from roundrobin.models import SessionSchedule

app = Flask(__name__)

# In-memory cache of generated schedules, keyed by session id. The lab runs one
# session at a time on a given machine, so a simple process-local cache is enough
# and keeps participant data out of any persistent store.
_CACHE: dict[str, SessionSchedule] = {}

OUTPUT_ROOT = Path(__file__).resolve().parent / "output"

_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _parse_ids(raw: str) -> list[str]:
    """Split a free-text blob of ids (commas, spaces, or newlines) into a list."""
    parts = [p.strip() for p in re.split(r"[\s,]+", raw) if p.strip()]
    return parts


def _parse_participants(raw: str) -> list[Participant]:
    """Parse ids, optionally with a colour code as 'id:COLOR' (e.g. 101:B)."""
    out: list[Participant] = []
    for token in _parse_ids(raw):
        if ":" in token:
            pid, color = token.split(":", 1)
            out.append(Participant(pid=pid.strip(), color=color.strip() or None))
        else:
            out.append(Participant(pid=token))
    return out


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    session_id = (request.form.get("session_id") or "").strip()
    raw_ids = request.form.get("participant_ids") or ""
    rooms_raw = (request.form.get("rooms") or "").strip()
    prompts_raw = (request.form.get("prompts") or "").strip()
    seed_raw = (request.form.get("seed") or "").strip()

    errors: list[str] = []
    if not session_id or not _ID_RE.match(session_id):
        errors.append("Session id is required and must be letters/numbers/-/_ only.")

    participants = _parse_participants(raw_ids)
    for p in participants:
        if not _ID_RE.match(p.pid):
            errors.append(f"Participant id '{p.pid}' has invalid characters.")
    if len(participants) < 2:
        errors.append("Enter at least 2 participant ids.")

    n_rooms = None
    if rooms_raw:
        try:
            n_rooms = int(rooms_raw)
        except ValueError:
            errors.append("Rooms must be a whole number.")

    seed = None
    if seed_raw:
        try:
            seed = int(seed_raw)
        except ValueError:
            errors.append("Seed must be a whole number.")

    prompts = _parse_ids(prompts_raw) if prompts_raw else ["Topic A", "Topic B"]

    if errors:
        return render_template("index.html", errors=errors, form=request.form)

    try:
        schedule = build_schedule(
            session_id=session_id,
            participants=participants,
            n_rooms=n_rooms,
            prompts=prompts,
            seed=seed,
        )
    except ValueError as exc:
        return render_template("index.html", errors=[str(exc)], form=request.form)

    problems = verify_schedule(schedule)
    _CACHE[session_id] = schedule

    return render_template(
        "schedule.html",
        schedule=schedule,
        location_map=next_location_map(schedule),
        problems=problems,
    )


@app.route("/session/<session_id>")
def session_board(session_id: str):
    schedule = _CACHE.get(session_id)
    if schedule is None:
        abort(404)
    return render_template(
        "schedule.html",
        schedule=schedule,
        location_map=next_location_map(schedule),
        problems=verify_schedule(schedule),
    )


@app.route("/download/<session_id>/master.csv")
def download_master(session_id: str):
    schedule = _CACHE.get(session_id)
    if schedule is None:
        abort(404)
    paths = write_all(schedule, OUTPUT_ROOT)
    return send_file(
        Path(paths["master_csv"]),
        as_attachment=True,
        download_name=f"session_{session_id}_master.csv",
    )


@app.route("/download/<session_id>/bundle.zip")
def download_bundle(session_id: str):
    """Zip the whole output bundle (master CSV + room controller files)."""
    schedule = _CACHE.get(session_id)
    if schedule is None:
        abort(404)
    paths = write_all(schedule, OUTPUT_ROOT)
    session_dir = Path(paths["session_dir"])

    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in session_dir.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(session_dir))
    mem.seek(0)
    return send_file(
        mem,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"session_{session_id}_bundle.zip",
    )


if __name__ == "__main__":
    # host=127.0.0.1 keeps it local-only (no exposure on the lab network).
    app.run(host="127.0.0.1", port=5000, debug=True)
