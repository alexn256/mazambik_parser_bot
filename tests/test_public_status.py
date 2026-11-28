import json

from public_status import build_public_status, write_public_status


def _day(now=None, schedule=None, updated_at="26.11.2026 20:11"):
    return {
        "updated_at": updated_at,
        "schedule": schedule if schedule is not None else {},
        "now": now,
    }


class TestBuildPublicStatus:
    def test_no_live_day_returns_none(self):
        state = {"06.04.2026": _day(now=None), "08.04.2026": _day(now=None)}
        assert build_public_status(state) is None

    def test_empty_state_returns_none(self):
        assert build_public_status({}) is None

    def test_picks_the_day_with_now(self):
        state = {
            "26.11.2026": _day(now=None, updated_at="old"),
            "27.11.2026": _day(now={"on": ["1.1"], "off": [], "switching": []}, updated_at="new"),
        }
        payload = build_public_status(state)
        assert payload["updated_at"] == "new"

    def test_picks_the_latest_day_when_both_still_carry_a_now(self):
        # Right after a day rolls over, the provider stops sending updates for
        # the old date, so its `now` is never cleared — only overwritten once
        # that date is pruned from state. Inserted first (older date first in
        # the dict), it must still lose to the newer day's live `now`.
        state = {
            "27.11.2026": _day(now={"on": [], "off": ["1.1"], "switching": []}, updated_at="stale"),
            "28.11.2026": _day(now={"on": ["1.1"], "off": [], "switching": []}, updated_at="fresh"),
        }
        payload = build_public_status(state)
        assert payload["updated_at"] == "fresh"
        assert payload["queues"]["1.1"] == "on"

    def test_maps_on_off_switching_to_queues(self):
        now = {"on": ["1.1", "2.1"], "off": ["1.2"], "switching": ["3.2"]}
        state = {"27.11.2026": _day(now=now)}
        payload = build_public_status(state)
        assert payload["queues"] == {
            "1.1": "on",
            "2.1": "on",
            "1.2": "off",
            "3.2": "switching",
        }

    def test_schedule_passes_through_unchanged(self):
        schedule = {"1.1": [{"start": "00:00", "end": "02:30"}]}
        state = {"27.11.2026": _day(now={"on": [], "off": [], "switching": []}, schedule=schedule)}
        payload = build_public_status(state)
        assert payload["schedule"] == schedule

    def test_missing_on_off_switching_keys_dont_crash(self):
        state = {"27.11.2026": _day(now={})}
        payload = build_public_status(state)
        assert payload["queues"] == {}


class TestWritePublicStatus:
    def test_writes_file(self, tmp_path):
        path = tmp_path / "status.json"
        state = {"27.11.2026": _day(now={"on": ["1.1"], "off": [], "switching": []})}
        write_public_status(state, str(path))
        written = json.loads(path.read_text(encoding="utf-8"))
        assert written["queues"] == {"1.1": "on"}

    def test_creates_parent_directory(self, tmp_path):
        path = tmp_path / "nested" / "status.json"
        state = {"27.11.2026": _day(now={"on": [], "off": [], "switching": []})}
        write_public_status(state, str(path))
        assert path.exists()

    def test_no_live_day_leaves_existing_file_untouched(self, tmp_path):
        path = tmp_path / "status.json"
        path.write_text('{"keep": "me"}', encoding="utf-8")
        write_public_status({}, str(path))
        assert json.loads(path.read_text(encoding="utf-8")) == {"keep": "me"}

    def test_no_temp_file_left_behind(self, tmp_path):
        path = tmp_path / "status.json"
        state = {"27.11.2026": _day(now={"on": [], "off": [], "switching": []})}
        write_public_status(state, str(path))
        assert list(tmp_path.iterdir()) == [path]

    def test_file_is_world_readable(self, tmp_path):
        path = tmp_path / "status.json"
        state = {"27.11.2026": _day(now={"on": [], "off": [], "switching": []})}
        write_public_status(state, str(path))
        assert path.stat().st_mode & 0o777 == 0o644
