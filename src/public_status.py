"""Adapter: project the bot's own multi-date `state` into the small,
stable contract the map site (kremen-svitlo-map, a separate project) polls
as its `status.json` — just today's live per-queue state plus its full-day
schedule. Rewritten after every state save so the two projects only ever
need to agree on this one file's shape.
"""
import json
import os
import tempfile


def _pick_live_day(state: dict) -> dict | None:
    """The one date entry (of the at most 2 kept) whose `now` box is
    present — that is the site's own signal for "this is the day covering
    the actual current moment" (see `state.py` / `poe_source.py`:
    _parse_now_info is only ever attached to that day's block)."""
    for entry in state.values():
        if entry.get("now") is not None:
            return entry
    return None


def build_public_status(state: dict) -> dict | None:
    """None when no kept date currently carries a live `now` box (e.g. right
    at the day boundary before the provider republishes) — callers should
    just skip the write and leave the previous status.json standing."""
    day = _pick_live_day(state)
    if day is None:
        return None

    now = day["now"]
    queues: dict[str, str] = {}
    for q in now.get("on", []):
        queues[q] = "on"
    for q in now.get("off", []):
        queues[q] = "off"
    for q in now.get("switching", []):
        queues[q] = "switching"

    return {
        "updated_at": day.get("updated_at"),
        "queues": queues,
        "schedule": day.get("schedule") or {},
    }


def write_public_status(state: dict, path: str) -> None:
    """Atomically write the adapted status (write to temp, then rename) —
    same pattern as `state.save_state`, so a webserver reading the file
    never catches a half-written payload."""
    payload = build_public_status(state)
    if payload is None:
        return

    dir_name = os.path.dirname(os.path.abspath(path))
    os.makedirs(dir_name, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dir_name, suffix=".json.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        # mkstemp creates the file 0600; this one is meant for a webserver to
        # serve to the public, so it needs to be world-readable.
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
