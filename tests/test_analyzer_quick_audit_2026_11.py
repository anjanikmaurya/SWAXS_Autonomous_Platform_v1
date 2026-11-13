"""Analyser quick audit, November 2026 (AQ1 to AQ5).

AQ1  q unit read from the column label, not from any "å" in the header
AQ2  a restart keeps the `expired` flag, so a late result still replaces the failure
AQ3  Continue replays what the loop LEARNED (ledger) and the operator's accept
AQ4  Start validates the target on the server, before anything is cleared
AQ5  Continue reads the reactor's configured feedback folder; status snapshot under the lock
"""
from __future__ import annotations

import importlib.util as u
import json
import sys

import pytest


def _load(tag: str, path: str = "analyzer/app.py"):
    spec = u.spec_from_file_location(tag, path)
    m = u.module_from_spec(spec)
    sys.modules[tag] = m
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def _no_threads(monkeypatch):
    monkeypatch.delenv("SWAXS_RESUME", raising=False)
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")


@pytest.fixture
def an(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    (tmp_path / "1D" / "SAXS" / "Conditions").mkdir(parents=True)
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path))
    return _load(f"an_aq_{tmp_path.name}")


START = {"target_size": 2.5, "tolerance": 0.3, "pdi_cap": 0.1, "budget": 20, "n_init": 4}


# ── AQ1 ──────────────────────────────────────────────────────────────────────
def test_a_path_with_a_ring_does_not_make_q_angstrom(an):
    hdr = ["# SAXS/WAXS background-subtracted data",
           "# Columns: q_nm-1  I  sigma",
           "# Sample       : /data/Pålsson_2026/Au_50Å_sample_SAXS.dat",
           "# Background   : /data/Pålsson_2026/blank_SAXS.dat",
           "# q_nm-1  I  sigma"]
    assert an._q_is_angstrom(hdr) is False
    assert an._q_is_angstrom(["# Columns: q_A-1  I  sigma", "# Sample: /data/x.dat"]) is True
    assert an._q_is_angstrom(["# header only"]) is False


# ── AQ4 ──────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("bad", [{"tolerance": 0}, {"pdi_cap": -1}, {"budget": "x"},
                                 {"target_size": "nan"}, {"budget": 2.5}, {"tolerance": "inf"}])
def test_start_refuses_a_bad_target_before_touching_conditions(an, bad):
    cond = an._resolve_cond()
    keep = cond / "Run0_r001.txt"
    keep.write_text("T_reac 240\n", encoding="utf-8")
    r = an.app.test_client().post("/api/campaign/start", json={**START, **bad})
    assert r.status_code == 400, bad
    assert an._campaign is None
    assert keep.exists(), "a refused Start must not set the old conditions aside"


# ── AQ2 ──────────────────────────────────────────────────────────────────────
def test_late_result_for_an_expired_condition_still_counts_after_a_restart(tmp_path, monkeypatch):
    pytest.importorskip("scipy")
    (tmp_path / "1D" / "SAXS" / "Conditions").mkdir(parents=True)
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path))
    monkeypatch.setenv("SWAXS_RESUME", "1")
    a1 = _load("an_aq2_a")
    a1.app.test_client().post("/api/campaign/start", json=START)
    rid = list(a1._pending)[0]
    a1._pending_at[rid] = 0.0                      # issued long ago: expires now
    a1._expire_pending()
    rec = next(h for h in a1._campaign.history if h["recipe_id"] == rid)
    assert rec.get("expired") and rec["size"] is None
    a1._save_campaign()
    a2 = _load("an_aq2_b")
    a2._restore_campaign()
    rec2 = next(h for h in a2._campaign.history if h["recipe_id"] == rid)
    assert rec2.get("expired"), "the restart must keep the expired flag"
    n = len(a2._campaign.history)
    assert a2._campaign.replace_failed(rid, 2.5, 0.05, 0.9) is not None
    assert len(a2._campaign.history) == n, "the budget count is unchanged"


# ── AQ3 ──────────────────────────────────────────────────────────────────────
def test_ledger_records_what_was_told_and_the_accept(an):
    cl = an.app.test_client()
    cl.post("/api/campaign/start", json={**START, "expected_shape": "sphere"})
    rid = list(an._pending)[0]
    an._feed_campaign(f"{rid}_s_SAXS_subtracted.dat",
                      {"size": {"radius": 2.4}, "pdi": 0.05, "confidence": 0.9,
                       "model": "cylinder"})
    told = an._campaign_meta["told"][rid]
    assert told["size"] == 2.4 and told["held"] == "shape"
    assert cl.post("/api/campaign/accept", json={"recipe_id": rid}).get_json()["ok"]
    told = an._campaign_meta["told"][rid]
    assert told.get("accepted") is True and told.get("held") is None
    # and it is durable: in Results/campaign_<id>.json
    rec = json.loads((an._resolve_results() / f"campaign_{an._campaign_id}.json").read_text())
    assert rec["told"][rid]["accepted"] is True


def test_continue_replays_the_told_value_and_the_accept(tmp_path, monkeypatch):
    """The Fit file says 3.9 (a late AI refit), the loop learned 2.4 and the
    operator accepted it: Continue must replay 2.4, accepted, not held."""
    pytest.importorskip("scipy")
    sys.path.insert(0, "tests")
    import test_analyzer_resume as tr                                  # helpers
    az = tr.az
    for k, v in {"_project_root": str(tmp_path), "_sub_folder": "1D/SAXS/Subtracted",
                 "_cond_folder": "1D/SAXS/Conditions", "_results_folder": "1D/SAXS/Results",
                 "_gate_mode": "off", "_campaign": None, "_campaign_cfg": {},
                 "_campaign_meta": {}, "_campaign_id": "", "_run_tag": "", "_run_seq": 0,
                 "_pending": {}, "_pending_at": {}}.items():
        monkeypatch.setattr(az, k, v)
    fit = tr._fit_dir(tmp_path)
    rid = "Run9_r001"
    tr._write_feedback(tmp_path, rid, tr.PARAMS)
    tr._write_fit_record(fit, rid, "cid9", size=3.9, pdi=0.2, confidence=0.95,
                         written="2026-09-01T00:00:00")
    p = tr._write_campaign_record(tmp_path, campaign_id="cid9", run_no=9, run_tag="Run9", budget=25)
    rec = json.loads(p.read_text())
    rec["expected_shape"] = "sphere"
    rec["told"] = {rid: {"size": 2.4, "pdi": 0.05, "confidence": 0.9,
                         "model": "cylinder", "held": None, "accepted": True}}
    p.write_text(json.dumps(rec))
    monkeypatch.setattr(az, "_analyze_file", lambda p: None)
    az._continue_run()
    h = next(x for x in az._campaign.history if x["recipe_id"] == rid)
    assert h["size"] == 2.4 and h.get("accepted") is True and not h.get("held")
    assert az._campaign.held() == []


# ── AQ5 ──────────────────────────────────────────────────────────────────────
def test_continue_reads_the_configured_feedback_folder(an, tmp_path, monkeypatch):
    other = tmp_path / "fb_elsewhere"
    other.mkdir()
    (other / "Run3_r002.done.json").write_text(json.dumps(
        {"recipe": {"T_reac": 240, "F_tot": 80, "x_ODE": 0.2, "x_TOP": 0.1, "x_oley": 0.1}}))
    monkeypatch.setattr(an, "_feedback_dir", lambda: other)
    assert an._load_params_for_recipe("Run3_r002")["T_reac"] == 240.0


def test_status_builds_while_batches_change(an):
    an.app.test_client().post("/api/campaign/start", json=START)
    an._batches["x"] = {"items": {}, "last": 0}
    st = an._campaign_status()
    assert any(c["recipe_id"] == "x" for c in st["collecting"])
