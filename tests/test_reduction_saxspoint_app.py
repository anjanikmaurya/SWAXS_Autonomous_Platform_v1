"""Reduction app, SAXSpoint 700 routes (thin shell over src/reduction/saxspoint)."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z  # noqa: E402

FN = "20261029_Exp_Cu_BSNi3mm_SDD100mm_frames.h5z"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_PROJECT", str(tmp_path / "proj"))
    monkeypatch.setenv("SWAXS_NO_WATCH", "1")
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    (tmp_path / "proj").mkdir()
    import reduction.app as ra
    yield ra.app.test_client(), ra, tmp_path
    ra._sp_watcher.stop(wait=30)


def _data(tmp_path):
    p = write_h5z(tmp_path / "frames" / "S" / "S_000_SAXS_CuSource" / FN, dist_m=0.10)
    t = time.time() - 60
    os.utime(p, (t, t))
    return tmp_path / "frames"


def test_page_has_the_instrument_choice_and_the_saxspoint_panel(client):
    c, _, _ = client
    html = c.get("/").data
    assert b'data-inst="saxspoint"' in html and b'id="tab-sp-setup"' in html and b"spSetInstrument" in html


def test_instrument_choice_is_remembered(client):
    c, _, _ = client
    assert c.get("/api/instrument").get_json()["instrument"] == "bl15"
    c.post("/api/instrument", json={"instrument": "saxspoint"})
    assert c.get("/api/instrument").get_json()["instrument"] == "saxspoint"
    assert c.post("/api/instrument", json={"instrument": "x"}).status_code == 400


def test_settings_calibration_scan_test_run(client):
    c, ra, tmp = client
    data = _data(tmp)
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(data)
    s["masks"]["beamstop"] = False
    s["masks"]["shadow"] = "off"
    assert c.post("/api/saxspoint/settings", json=s).get_json()["ok"]
    assert (tmp / "proj" / "SAXSpoint700_config.yml").is_file()
    sc = c.get("/api/saxspoint/scan").get_json()
    assert sc["missing_calibrations"] == [{"sdd_mm": 100, "source": "Cu"}]
    assert c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu"}).status_code == 400
    cal = c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1}).get_json()
    assert cal["calibrations"][0]["distance_m"] == 0.1
    assert c.get("/api/saxspoint/scan").get_json()["missing_calibrations"] == []
    t = c.post("/api/saxspoint/test", json={}).get_json()
    assert t["ok"] and len(t["q"]) > 20 and not (tmp / "proj" / "1D").exists()     # a test writes nothing
    r = c.post("/api/saxspoint/run", json={"wait": True}).get_json()
    assert r["ok"] and len(r["summary"]["reduced"]) == 1
    assert (tmp / "proj" / "1D" / "SAXS" / "Reduction" / "S_0001_SAXS.dat").is_file()
    assert any("S_0001_SAXS.dat" in x["msg"] for x in list(ra._log_buffer))         # in the live log


def test_only_one_watcher_at_a_time(client):
    c, ra, tmp = client
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(_data(tmp))
    c.post("/api/saxspoint/settings", json=s)
    assert c.post("/api/saxspoint/monitor/start", json={"interval": 60}).get_json()["ok"]
    assert c.get("/api/saxspoint/monitor/status").get_json()["monitoring"]
    bl = c.post("/api/monitor/start", json={"config": {"data_directory": str(tmp)}, "interval": 5}).get_json()
    assert not bl["ok"] and "SAXSpoint" in bl["error"]
    assert not c.post("/api/saxspoint/run", json={"wait": True}).get_json()["ok"]
    c.post("/api/saxspoint/monitor/stop")                       # asks; the pass ends after its measurement
    for _ in range(200):
        if not c.get("/api/saxspoint/monitor/status").get_json()["running"]:
            break
        time.sleep(0.05)
    assert not c.get("/api/saxspoint/monitor/status").get_json()["monitoring"]


def test_the_panel_is_generated_from_the_mockup_and_up_to_date():
    """reduction/templates/_saxspoint_panel.html must be what tools/build_saxspoint_panel.py
    makes from mockup v23: edit the mockup builder or the tool, then rerun it."""
    import importlib.util
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("bsp", root / "tools" / "build_saxspoint_panel.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (root / "reduction" / "templates" / "_saxspoint_panel.html").read_text(encoding="utf-8") == mod.build()


def test_every_wired_control_exists_and_every_live_control_is_wired():
    import re
    from bs4 import BeautifulSoup
    root = Path(__file__).resolve().parents[1] / "reduction" / "templates"
    js = (root / "_saxspoint_js.html").read_text(encoding="utf-8")
    soup = BeautifulSoup((root / "_saxspoint_panel.html").read_text(encoding="utf-8"), "html.parser")
    ids = {e["id"] for e in soup.find_all(id=True)}
    block = js[js.index("const SP_FIELDS = ["):js.index("];", js.index("const SP_FIELDS = ["))]
    fields = re.findall(r"\['([A-Za-z0-9_\-]+)', '[A-Za-z_.0-9]+'", block)
    assert fields and not [f for f in fields if f not in ids]
    used = set(re.findall(r"'([A-Za-z0-9_\-]+)'", js))
    single_choice = {"g_qt", "n_sag", "i_st", "p_1d", "o_late", "o_when"}     # only the built option is enabled
    live = [e["id"] for e in soup.select("#tab-sp-setup input, #tab-sp-setup select")
            if e.get("id") and not e.has_attr("disabled") and e["id"] not in single_choice]
    assert [i for i in live if i not in used] == []


def test_not_built_options_are_tagged_and_locked():
    from bs4 import BeautifulSoup
    root = Path(__file__).resolve().parents[1] / "reduction" / "templates"
    soup = BeautifulSoup((root / "_saxspoint_panel.html").read_text(encoding="utf-8"), "html.parser")
    for i in ("p_wm", "e_ba", "e_pdhl", "e_atl"):                       # still not built
        assert soup.find(id=i).has_attr("disabled"), i
    for i in ("a_des", "e_pdh", "p_gap", "i_qmap", "g_qc", "s1prot", "n_std",   # built since
              "g_fm", "c4-geometry-from-5", "c4-geometry-from-6", "c5-transmission-check-0", "e_n2", "e_n7",
              "advanced-desmear-line-collimation-0", "advanced-desmear-line-collimation-4"):
        assert not soup.find(id=i).has_attr("disabled"), i
    assert "not built" not in soup.find(id="a_des").find("option", attrs={"value": "lw"}).get_text()
    assert not soup.find(id="a_des").find("option", attrs={"value": "lw"}).has_attr("disabled")
    assert not soup.find(id="o_when").find("option", attrs={"value": "after"}).has_attr("disabled")   # built Dec 2026
    assert "(not built yet)" not in soup.find(id="g_src").find("option", attrs={"value": "fit"}).get_text()
    assert soup.find(id="c5-transmission-check-0")["value"] == "0"          # opt-in
    assert len(soup.select(".nb-tag")) == 4
    assert soup.find(id="readyCard") is None and soup.find(id="sp-ready") is None    # the whole top bar removed
    assert "Ready to watch" not in str(soup)


def test_repo_route_serves_manuals_and_docs_only(client):
    c, _, _ = client
    assert c.get("/repo/docs/ERROR_PROPAGATION.md").status_code == 200
    assert c.get("/repo/src/manifest.py").status_code == 404
    assert c.get("/repo/docs/../src/manifest.py").status_code == 404


# ── paths follow the hub project (December 2026 audit) ───────────────────────
def test_default_data_folder_is_the_project_2d_folder_without_a_saxs_subfolder(tmp_path):
    from src.reduction.saxspoint.settings import load_settings
    s = load_settings(str(tmp_path))
    assert Path(s.data_directory) == tmp_path / "2D"
    assert s.out_root == tmp_path / "1D" and s.poni_dir == tmp_path / "poni"


def test_folders_inside_the_project_are_saved_relative_and_follow_a_moved_project(tmp_path):
    import shutil
    import yaml
    from src.reduction.saxspoint.settings import load_settings, save_settings
    a = tmp_path / "projA"
    (a / "2D" / "run1").mkdir(parents=True)
    s = load_settings(str(a))
    s.data_directory = str(a / "2D" / "run1")
    s.poni_directory = str(a / "calib")
    s.output_directory = "/somewhere/else/1D"                  # outside: stays absolute
    save_settings(s)
    raw = yaml.safe_load((a / "SAXSpoint700_config.yml").read_text())
    assert raw["data_directory"] == "2D/run1" and raw["poni_directory"] == "calib"
    assert raw["output_directory"] == "/somewhere/else/1D"
    b = tmp_path / "projB"
    shutil.move(str(a), str(b))
    s2 = load_settings(str(b))
    assert Path(s2.data_directory) == b / "2D" / "run1" and Path(s2.poni_directory) == b / "calib"


def test_relative_config_paths_mean_inside_the_project(client):
    c, ra, tmp = client
    proj = tmp / "proj"
    r = c.post("/api/saxspoint/config", json={"action": "save", "path": "configs/sp.yml"}).get_json()
    assert r["ok"] and Path(r["path"]) == proj / "configs" / "sp.yml"
    assert c.post("/api/saxspoint/config", json={"action": "load", "path": "configs/sp.yml"}).get_json()["ok"]
    assert c.post("/api/save-config", json={"path": "bl.yml", "config": {"a": 1}}).get_json()["path"] == str(proj / "bl.yml")


def test_the_watcher_reads_changed_settings_and_stops_when_the_project_changes(client):
    c, ra, tmp = client
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(_data(tmp))
    c.post("/api/saxspoint/settings", json=s)
    assert c.post("/api/saxspoint/monitor/start", json={"interval": 1}).get_json()["ok"]
    s["masks"]["beamstop"] = False
    s["masks"]["shadow"] = "off"
    c.post("/api/saxspoint/settings", json=s)                   # changed while watching
    other = tmp / "other"
    other.mkdir()
    c.post("/api/set_project", json={"path": str(other)})
    time.sleep(0.5)
    assert not ra._sp_watcher.alive
    assert any("project changed" in x["msg"] for x in list(ra._log_buffer))


def test_run_now_can_reprocess(client):
    c, ra, tmp = client
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(_data(tmp)); s["masks"]["beamstop"] = False; s["masks"]["shadow"] = "off"
    c.post("/api/saxspoint/settings", json=s)
    c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1})
    assert len(c.post("/api/saxspoint/run", json={"wait": True}).get_json()["summary"]["reduced"]) == 1
    again = c.post("/api/saxspoint/run", json={"wait": True}).get_json()["summary"]
    assert again["reduced"] == [] and again["unchanged"] == 1
    assert len(c.post("/api/saxspoint/run", json={"reprocess": True, "wait": True}).get_json()["summary"]["reduced"]) == 1


def test_an_older_saxspoint_yml_is_read_then_saved_under_the_new_name(tmp_path):
    import yaml
    from src.reduction.saxspoint.settings import load_settings, save_settings
    (tmp_path / "saxspoint.yml").write_text(yaml.safe_dump({"data_directory": "2D/run7", "tiles_expected": 4}))
    s = load_settings(str(tmp_path))
    assert s.tiles_expected == 4 and Path(s.data_directory) == tmp_path / "2D" / "run7"
    save_settings(s)
    assert (tmp_path / "SAXSpoint700_config.yml").is_file()
    assert load_settings(str(tmp_path)).tiles_expected == 4


def test_run_now_runs_in_the_background_and_stops_cleanly(client):
    c, ra, tmp = client
    data = tmp / "frames"
    for s_ in "ABCDE":
        p = write_h5z(data / s_ / f"{s_}_000_SAXS_CuSource" / FN, dist_m=0.10, seed=ord(s_))
        t = time.time() - 60
        os.utime(p, (t, t))
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(data); s["masks"]["beamstop"] = False; s["masks"]["shadow"] = "off"
    c.post("/api/saxspoint/settings", json=s)
    c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1})
    r = c.post("/api/saxspoint/run", json={}).get_json()
    assert r["ok"] and r["started"]
    assert not c.post("/api/saxspoint/run", json={}).get_json()["ok"]          # one at a time
    assert not c.post("/api/monitor/start", json={"config": {"data_directory": str(tmp)}, "interval": 5}).get_json()["ok"]
    assert c.post("/api/saxspoint/run/stop").get_json()["ok"]
    for _ in range(200):
        st = c.get("/api/saxspoint/monitor/status").get_json()
        if not st["running"]:
            break
        time.sleep(0.05)
    assert not st["running"] and st["summary"]["stopped"] in (True, False)
    done = len(st["summary"]["reduced"])
    assert done < 5 or not st["summary"]["stopped"]
    rest = c.post("/api/saxspoint/run", json={"wait": True}).get_json()["summary"]
    assert len(rest["reduced"]) + done == 5                          # nothing done twice, nothing lost


def test_inspect_tab_shows_a_reduced_sample(client):
    c, ra, tmp = client
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(_data(tmp)); s["masks"]["beamstop"] = False; s["masks"]["shadow"] = "off"
    c.post("/api/saxspoint/settings", json=s)
    c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1})
    assert c.get("/api/saxspoint/inspect").get_json()["samples"] == []          # nothing reduced yet
    c.post("/api/saxspoint/run", json={"wait": True})
    idx = c.get("/api/saxspoint/inspect").get_json()["samples"]
    assert idx == [{"sample": "S", "idx": 1, "configs": ["SAXS Cu"], "blank": False}]
    v = c.post("/api/saxspoint/inspect/sample", json={"sample": "S", "idx": 1}).get_json()
    assert v["ok"] and v["configs"][0]["summary"]["tiles"] == 1 and len(v["configs"][0]["curve"]["q"]) > 10
    assert v["merged"] and v["configs"][0]["images"].get("detector")                # the pipeline's 2D images
    r = c.get("/api/saxspoint/inspect/file?rel=" + v["configs"][0]["images"]["detector"])
    assert r.status_code == 200 and r.mimetype == "image/png"
    assert c.get("/api/saxspoint/inspect/file?rel=../SAXSpoint700_config.yml").status_code == 404   # output folder only
    b = c.post("/api/saxspoint/inspect/beam", json={"sample": "S", "idx": 1, "config": "SAXS", "source": "Cu"}).get_json()
    assert b["ok"] and b["T_file"] == pytest.approx(0.4) and set(b["images"]) >= {"beam_direct", "beam_trans"}
    assert not c.post("/api/saxspoint/inspect/sample", json={"sample": "nope", "idx": 1}).get_json()["ok"]


def test_inspect_tab_per_instrument_and_after_run_and_monitor(client):
    """December 2026: an Inspect tab for each instrument (SAXSpoint 700 and BL 1-5), sharing styles and the plot."""
    c, _, _ = client
    html = c.get("/").get_data(as_text=True)
    assert html.index('data-tab="run"') < html.index('data-tab="inspect"')
    assert 'id="tab-sp-inspect"' in html and 'id="tab-bl-inspect"' in html and html.count("function inspPlot(") == 1
    js = (Path(__file__).resolve().parents[1] / "reduction" / "templates" / "_saxspoint_js.html").read_text()
    assert "'tab-sp-inspect' : 'tab-bl-inspect'" in js


def test_inspect_tiles_check_preview_and_exclude(client):
    c, ra, tmp = client
    d = tmp / "frames" / "S" / "S_000_SAXS_CuSource"
    for t in ("11", "12"):
        p = write_h5z(d / FN.replace("_frames", f"_Pano{t}_frames"), dist_m=0.10)
        os.utime(p, (time.time() - 60, time.time() - 60))
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(tmp / "frames"); s["masks"]["beamstop"] = False; s["masks"]["shadow"] = "off"
    s["masks"]["direct_beam"] = "keep"; s["tiles_expected"] = 2
    c.post("/api/saxspoint/settings", json=s)
    c.post("/api/saxspoint/calibration", json={"sdd_mm": 100, "source": "Cu", "distance_m": 0.1})
    c.post("/api/saxspoint/run", json={"wait": True})
    r = c.post("/api/saxspoint/inspect/tiles", json={"sample": "S", "idx": 1, "config": "SAXS", "source": "Cu",
                                                     "exclude": ["12"]}).get_json()
    assert r["ok"], r
    assert {t["tile"] for t in r["tiles"]} == {"11", "12"} and r["preview"]["without"] == ["12"]
    assert len(r["curve_now"]["q"]) > 10 and len(r["preview"]["curve"]["q"]) > 10
    e = c.post("/api/saxspoint/inspect/exclude", json={"sample": "S", "idx": 1, "config": "SAXS", "source": "Cu",
                                                      "tiles": ["12", "11"], "reason": "x"}).get_json()
    assert e["ok"] and e["tiles"] == ["12"]                                  # never the centre tile
    assert c.get("/api/saxspoint/settings").get_json()["settings"]["tile_exclusions"]["S 0001 SAXS Cu"]["tiles"] == ["12"]
    again = c.post("/api/saxspoint/run", json={"wait": True}).get_json()["summary"]
    assert len(again["reduced"]) == 1                                          # reduced again without tile 12
    assert c.post("/api/saxspoint/inspect/exclude", json={"sample": "S", "idx": 1, "config": "SAXS", "source": "Cu",
                                                         "tiles": []}).get_json()["tile_exclusions"] == {}


def test_sample_table_check_uses_and_keeps_the_path_in_the_box(client):
    c, ra, tmp = client
    data = _data(tmp)
    s = c.get("/api/saxspoint/settings").get_json()["settings"]
    s["data_directory"] = str(data)
    assert c.post("/api/saxspoint/settings", json=s).get_json()["ok"]
    (tmp / "proj" / "t.csv").write_text("sample,composition\nS,SiO2\n")
    r = c.get("/api/saxspoint/sample_table", query_string={"path": str(tmp / "proj" / "t.csv")}).get_json()
    assert r["ok"] and r["missing"] == [] and r["sample_table"] == "t.csv"      # absolute inside the project: relative
    assert c.get("/api/saxspoint/settings").get_json()["settings"]["sample_table"] == "t.csv"


def test_reduction_page_has_no_duplicate_ids(client):
    """Both instruments' panels are on one page: a repeated id (the BL 1-5 and SAXSpoint step cards were both
    c1-c8) made the SAXSpoint step chips open the hidden BL 1-5 cards."""
    import collections
    import re
    c, _, _ = client
    html = c.get("/").get_data(as_text=True)
    dup = {k: n for k, n in collections.Counter(re.findall(r'\sid="([^"]+)"', html)).items() if n > 1}
    assert not dup, dup


def test_settings_route_merges_or_refuses_instead_of_overwriting(client):
    """GET gives the file's version; a POST from an older version keeps the other changes made to the file
    (200, 'outside' listed) and refuses where the same setting changed (409, 'both' listed)."""
    import yaml
    c, ra, tmp = client
    g = c.get("/api/saxspoint/settings").get_json()
    assert g["ok"] and "version" in g
    c.post("/api/saxspoint/settings", json={**g["settings"], "_base_version": g["version"]})
    g = c.get("/api/saxspoint/settings").get_json()
    f = next(tmp.rglob("SAXSpoint700_config.yml"))
    d = yaml.safe_load(f.read_text()); d["integration"]["npt"] = 777
    f.write_text(yaml.safe_dump(d, sort_keys=False))                                  # edited outside the page
    v = c.get("/api/saxspoint/settings/version").get_json()
    assert v["version"] != g["version"]
    page = g["settings"]; page["merge"]["join_q"] = [15.0]
    r = c.post("/api/saxspoint/settings", json={**page, "_base_version": g["version"]})
    assert r.status_code == 200 and "integration.npt" in r.get_json()["outside"]
    assert r.get_json()["settings"]["integration"]["npt"] == 777
    page = r.get_json()["settings"]; base = r.get_json()["version"]
    d = yaml.safe_load(f.read_text()); d["merge"]["join_q"] = [14.0]
    f.write_text(yaml.safe_dump(d, sort_keys=False))
    page["merge"]["join_q"] = [16.0]
    r = c.post("/api/saxspoint/settings", json={**page, "_base_version": base})
    assert r.status_code == 409 and "merge.join_q" in r.get_json()["both"]
    assert yaml.safe_load(f.read_text())["merge"]["join_q"] == [14.0]                 # the file was not touched


def test_bl15_save_as_yaml_never_overwrites_a_file_it_did_not_load(client, tmp_path):
    """BL 1-5 Save as YAML: an existing file not loaded by the page, or changed since, needs the user's OK."""
    import yaml
    c, ra, tmp = client
    proj = tmp / "proj"; proj.mkdir(exist_ok=True)
    f = proj / "config.yml"; f.write_text(yaml.safe_dump({"npt_radial": 500}))
    r = c.post("/api/save-config", json={"config": {"npt_radial": 1000}, "path": str(f)})
    assert r.status_code == 409 and r.get_json()["never_loaded"] and yaml.safe_load(f.read_text())["npt_radial"] == 500
    v = c.post("/api/load-config", json={"path": str(f)}).get_json()["version"]
    f.write_text(yaml.safe_dump({"npt_radial": 600}))                                # changed elsewhere after loading
    r = c.post("/api/save-config", json={"config": {"npt_radial": 1000}, "path": str(f), "base_version": v})
    assert r.status_code == 409 and not r.get_json()["never_loaded"]
    v = c.post("/api/load-config", json={"path": str(f)}).get_json()["version"]
    r = c.post("/api/save-config", json={"config": {"npt_radial": 1000}, "path": str(f), "base_version": v})
    assert r.status_code == 200 and yaml.safe_load(f.read_text())["npt_radial"] == 1000
    r = c.post("/api/save-config", json={"config": {"npt_radial": 2}, "path": str(f), "force": True})
    assert r.status_code == 200 and yaml.safe_load(f.read_text())["npt_radial"] == 2
