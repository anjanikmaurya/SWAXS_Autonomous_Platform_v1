"""
tests/test_campaign_one_instrument.py: one campaign, one X-ray instrument (Nov 2026).

Beamline 1-5 and the SAXSpoint 700 give different data (flux, q-range,
resolution, background), so a campaign must never learn from both.

* Reactor: the X-ray instrument cannot change while conditions from the
  Conditions folder (the Analyser campaign) are queued; typed ones are re-checked.
* Analyser: a campaign records the reactor's instrument at Start; a result
  measured on another instrument is HELD (Accept lets it count), and the campaign
  pauses instead of writing a new condition while the reactor is set to another one.
"""
from __future__ import annotations

import importlib.util as u
import json
import sys

import pytest
import yaml

from src.runstate import save_state


# ── reactor ──────────────────────────────────────────────────────────────────
RECIPE = {"T_reac": 240, "F_tot": 80, "x_ODE": 0.2, "x_TOP": 0.1, "x_oley": 0.1}


def _ctl(tmp_path):
    from src.reactor import ReactorController
    cfg = yaml.safe_load(open("reactor/config.yml"))
    cfg["spec"]["simulator"]["enabled"] = False
    cfg["spec"]["data_dir"] = str(tmp_path / "proj")
    cfg["project_root"] = str(tmp_path / "proj")
    return ReactorController(cfg, backend="mock")


def test_campaign_conditions_never_move_to_another_instrument(tmp_path):
    c = _ctl(tmp_path)
    try:
        c.submit({**RECIPE, "recipe_id": "Run6_r021"}, source="folder:Run6_r021.txt")
        ok, why = c.set_instruments("saxspoint", "separate")
        assert not ok and "Analyser campaign" in why and "Run6_r021" in why
        assert c.measure == "beamline" and len(c.queue) == 1
        # the heater alone may change: the data still come from the same instrument
        ok, why = c.set_instruments("beamline", "separate")
        assert ok, why
        c.clear_queue()
        assert c.set_instruments("saxspoint", "separate")[0]
    finally:
        c.shutdown()


def test_typed_conditions_are_only_re_checked(tmp_path):
    c = _ctl(tmp_path)
    try:
        c.submit({**RECIPE, "recipe_id": "manual1"}, source="form")
        ok, why = c.set_instruments("saxspoint", "separate")
        assert ok, why
        assert len(c.queue) == 1
    finally:
        c.shutdown()


# ── analyser ─────────────────────────────────────────────────────────────────
def _load(tag: str):
    spec = u.spec_from_file_location(tag, "analyzer/app.py")
    m = u.module_from_spec(spec)
    sys.modules[tag] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def an(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    monkeypatch.delenv("SWAXS_RESUME", raising=False)
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")
    (tmp_path / "1D" / "SAXS" / "Conditions").mkdir(parents=True)
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path))
    save_state(str(tmp_path), "reactor_instruments", {"measure": "beamline", "heater": "instrument"})
    return _load(f"an_ins_{tmp_path.name}")


def _start(an):
    cl = an.app.test_client()
    r = cl.post("/api/campaign/start", json={"target_size": 2.5, "tolerance": 0.3,
                                             "pdi_cap": 0.1, "budget": 20, "n_init": 4})
    assert r.get_json()["ok"], r.get_json()
    return cl


def _done(an, rid, instrument):
    d = an._feedback_dir(); d.mkdir(parents=True, exist_ok=True)
    (d / f"{rid}.done.json").write_text(json.dumps({"recipe_id": rid, "instrument": instrument}))


RES = {"size": {"radius": 2.5}, "pdi": 0.05, "confidence": 0.9, "model": "sphere"}


def test_the_campaign_records_its_instrument(an):
    cl = _start(an)
    assert an._campaign_meta["instrument"] == "beamline"
    assert cl.get("/api/campaign").get_json()["instrument"] == "beamline"


def test_a_result_from_another_instrument_is_held_and_can_be_accepted(an):
    cl = _start(an)
    rid = list(an._pending)[0]
    _done(an, rid, "saxspoint")
    an._feed_campaign(f"{rid}_s_SAXS_subtracted.dat", RES)
    st = cl.get("/api/campaign").get_json()
    assert st["status"] == "running", "a held on-target result must not end the run"
    assert st["held"][0]["recipe_id"] == rid and st["held"][0]["reason"] == "instrument"
    assert an._campaign.fit_surrogate() is None
    assert cl.post("/api/campaign/accept", json={"recipe_id": rid}).get_json()["ok"]
    assert an._campaign.status_str == "converged"


def test_a_result_from_the_same_instrument_counts(an):
    _start(an)
    rid = list(an._pending)[0]
    _done(an, rid, "beamline")
    an._feed_campaign(f"{rid}_s_SAXS_subtracted.dat", RES)
    assert not an._campaign.held()
    assert an._campaign.status_str == "converged"


def test_no_new_condition_while_the_reactor_uses_another_instrument(an, tmp_path):
    cl = _start(an)
    n_before = len(list(an._resolve_cond().glob("*.txt")))
    save_state(str(tmp_path), "reactor_instruments", {"measure": "saxspoint", "heater": "separate"})
    rid = list(an._pending)[0]
    _done(an, rid, "beamline")          # measured before the switch: counts
    an._feed_campaign(f"{rid}_s_SAXS_subtracted.dat",
                      {**RES, "size": {"radius": 9.0}})      # off target: the run goes on
    assert not an._campaign.held()
    assert an._paused, "the campaign must pause, not write a condition for the wrong instrument"
    assert len(list(an._resolve_cond().glob("*.txt"))) <= n_before
    st = cl.get("/api/campaign").get_json()
    assert st["paused"] and "SAXSpoint 700" in st["instrument_mismatch"]
    # switching back and Resume carries on
    save_state(str(tmp_path), "reactor_instruments", {"measure": "beamline", "heater": "instrument"})
    assert cl.post("/api/campaign/pause", json={"paused": False}).get_json()["paused"] is False


def test_an_older_campaign_without_an_instrument_holds_nothing(an):
    _start(an)
    an._campaign_meta.pop("instrument", None)
    rid = list(an._pending)[0]
    _done(an, rid, "saxspoint")
    assert an._held_for(rid, "sphere") is None
