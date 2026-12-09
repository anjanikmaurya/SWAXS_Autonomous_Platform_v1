"""Step 8: Beer-Lambert mass / volume scale after background, per configuration, optional per sample."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z  # noqa: E402
from test_saxspoint_pipeline import _fn, _old, _project, _settings  # noqa: E402

from src.reduction.saxspoint.absolute import check_sources, mu_rho, scale_for  # noqa: E402
from src.reduction.saxspoint.merge import MergeOptions  # noqa: E402
from src.reduction.saxspoint.pipeline import SaxspointPipeline  # noqa: E402
from src.utils.read_dat_metadata import read_dat_data_metadata  # noqa: E402

CU_NM = 0.15406


class _S:
    def __init__(self, **kw):
        self.normalise_to, self.absolute_factor, self.composition, self.composition_by_name = "mass", None, "SiO2", {}
        self.thickness_mm, self.thickness_by_name, self.density_g_cm3, self.density_by_name = None, {}, None, {}
        self.thickness_source, self.units_skip = "all", ("LaB6", "Water")
        self.merge = MergeOptions()
        self.__dict__.update(kw)


def test_mu_rho_of_silica_matches_the_tables():
    assert mu_rho("SiO2", 8048) == pytest.approx(36, rel=0.05)          # NIST: ~36 cm^2/g at Cu K-alpha


def test_areal_mass_from_beer_lambert_and_its_error():
    sc = scale_for(_S(), "FAU_C1", 0.4, 1e-6, CU_NM)
    m = -np.log(0.4) / mu_rho("SiO2", 1239.842 / CU_NM)
    assert sc["areal_mass_g_cm2"] == pytest.approx(m) and sc["divide"] == pytest.approx(m)
    assert sc["areal_mass_err"] == pytest.approx(1e-3 / 0.4 / mu_rho("SiO2", 1239.842 / CU_NM))
    assert sc["units"].startswith("per g/cm^2")                          # no K: relative per mass
    assert scale_for(_S(absolute_factor=2.0), "FAU_C1", 0.4, 0, CU_NM)["divide"] == pytest.approx(m / 2)
    assert scale_for(_S(absolute_factor=2.0), "FAU_C1", 0.4, 0, CU_NM)["units"] == "cm^2/g"


def test_optional_per_sample_and_never_the_blank_standards_or_thin_samples():
    s = _S(composition="", composition_by_name={"FAU": "SiO2"})
    assert scale_for(s, "FAU_C1", 0.4, 0, CU_NM)["divide"]
    assert scale_for(s, "MFI_C2", 0.4, 0, CU_NM)["divide"] is None      # no entry: stays relative
    assert scale_for(_S(), "Blank_C4", 0.4, 0, CU_NM)["divide"] is None
    assert scale_for(_S(), "Water_A", 0.4, 0, CU_NM)["divide"] is None
    assert "too close to 1" in scale_for(_S(), "FAU_C1", 0.995, 0, CU_NM)["note"]
    assert scale_for(_S(normalise_to="relative"), "FAU_C1", 0.4, 0, CU_NM)["divide"] is None


def test_volume_from_density_or_a_thickness_given():
    v = scale_for(_S(normalise_to="volume", density_g_cm3=2.0), "FAU_C1", 0.4, 0, CU_NM)
    m = scale_for(_S(), "FAU_C1", 0.4, 0, CU_NM)["areal_mass_g_cm2"]
    assert v["thickness_cm"] == pytest.approx(m / 2.0)
    assert scale_for(_S(normalise_to="volume"), "FAU_C1", 0.4, 0, CU_NM)["divide"] is None   # no density
    t = scale_for(_S(normalise_to="volume", thickness_mm=1.0, absolute_factor=3.0), "FAU_C1", 0.99, 0, CU_NM)
    assert t["divide"] == pytest.approx(0.1 / 3.0) and t["units"] == "cm^-1"


def test_cu_and_mo_areal_mass_must_agree():
    a = {("WAXS", "Cu", 100): {"areal_mass_g_cm2": 0.020}, ("WAXS", "Mo", 100): {"areal_mass_g_cm2": 0.0205}}
    assert check_sources(a) == []
    a[("WAXS", "Mo", 100)]["areal_mass_g_cm2"] = 0.024
    assert "+20 %" in check_sources(a)[0]


def test_pipeline_scales_each_subtracted_configuration_before_the_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
        _old(write_h5z(data / name / f"{name}_000_WAXS_CuSource" / _fn(30), dist_m=0.03, T=T))
    rel_p, mass_p = tmp_path / "rel", tmp_path / "mass"
    for p in (rel_p, mass_p):
        p.mkdir()
    proj_r, proj_m = _project(rel_p), _project(mass_p)
    merge = MergeOptions(mode="msplit", when="after")
    SaxspointPipeline(_settings(data, proj_r, merge=merge)).run_once()
    SaxspointPipeline(_settings(data, proj_m, merge=merge, normalise_to="mass", composition_by_name={"FAU": "SiO2"},
                                absolute_factor=2.0)).run_once()
    name = "1D/SAXS/Subtracted/FAU_C1_0001_SAXS_sub.dat"
    _, q, Ir, _, _ = read_dat_data_metadata(proj_r / name)
    _, q2, Im, _, _ = read_dat_data_metadata(proj_m / name)
    m = -np.log(0.37 / 0.9) / mu_rho("SiO2", 1239.842 / CU_NM)          # fixture: Cu wavelength
    i = len(q) // 2
    assert Im[i] == pytest.approx(Ir[i] * 2.0 / m, rel=0.02)
    txt = (proj_m / name).read_text()
    assert "Units: cm^2/g (SiO2)" in txt and "T/T_Blank 0.4111" in txt
    red = (proj_m / "1D/SAXS/Reduction/FAU_C1_0001_SAXS.dat").read_text()
    assert "Units" not in red                                           # before background: relative


def test_inspect_shows_the_units_per_configuration(tmp_path, monkeypatch):
    from src.reduction.saxspoint.inspect import sample_view                  # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
    proj = _project(tmp_path)
    st = _settings(data, proj, merge=MergeOptions(when="after"), normalise_to="mass", composition="SiO2")
    SaxspointPipeline(st).run_once()
    v = sample_view(st, "FAU_C1", 1)
    u = v["configs"][0]["summary"]["units"]
    assert u["areal_mass_g_cm2"] > 0 and u["units"].startswith("per g/cm^2")
    assert v["subtracted"] and v["subtracted"][0]["units"].startswith("per g/cm^2")


def test_the_longest_matching_pattern_wins():
    from src.reduction.saxspoint.absolute import by_name                     # noqa: PLC0415
    tab = {"FAU": "Na2Al2Si4O12", "NiFAU": "NiNa2Al2Si4O12", "SiO2": "SiO2", "NiSiO2": "NiSi4O8"}
    assert by_name("NiFAU_D1", "", tab) == "NiNa2Al2Si4O12" and by_name("FAU_C1", "", tab) == "Na2Al2Si4O12"
    assert by_name("NiSiO2_D4", "", tab) == "NiSi4O8" and by_name("SiO2_D3", "", tab) == "SiO2"


# ── the sample table (CSV / Excel) ───────────────────────────────────────────
def test_sample_table_csv_any_column_names_and_errors(tmp_path):
    from src.reduction.saxspoint.sample_table import read                  # noqa: PLC0415
    p = tmp_path / "s.csv"
    p.write_text("Note;Sample Name;Formula;Density (g/cm3)\nx;FAU;Na2Al2Si4O12;\ny;NiFAU;Ni0.1Na2Al2Si4O12;1,9\n"
                 "z;Bad;Qz2;\nw;Neg;SiO2;-1\n;;;\n")
    t = read(p)
    rows = {r["sample"]: r for r in t["rows"]}
    assert rows["FAU"]["composition"] == "Na2Al2Si4O12" and rows["NiFAU"]["density"] == pytest.approx(1.9)
    assert "composition" not in rows["Bad"] and "density" not in rows["Neg"]
    assert any("row 4 (Bad)" in e for e in t["errors"]) and any("row 5 (Neg)" in e for e in t["errors"])


def test_sample_table_template_and_excel(tmp_path):
    from src.reduction.saxspoint.sample_table import read, write_template  # noqa: PLC0415
    p = tmp_path / "s.xlsx"
    assert write_template(p, ["FAU_C1", "Blank_C4", "LaB6"], ["Blank", "LaB6"]) == 3
    with pytest.raises(FileExistsError):
        write_template(p, ["x"], [])
    import openpyxl                                                          # noqa: PLC0415
    wb = openpyxl.load_workbook(p)
    ws = wb.active
    assert [c.value for c in ws[1]][:2] == ["sample", "composition"] and ws["E2"].value == "Blank: never scaled"
    ws["B3"] = "SiO2"                                                        # FAU_C1 (sorted after Blank_C4)
    wb.save(p)
    assert {r["sample"]: r.get("composition") for r in read(p)["rows"]}["FAU_C1"] == "SiO2"


def test_pipeline_uses_the_table_page_rows_win_and_a_change_redoes_the_merge(tmp_path, monkeypatch):
    from src.reduction.saxspoint.sample_table import overview              # noqa: PLC0415
    monkeypatch.setenv("SWAXS_SLACK_WEBHOOK_URL", "")
    data = tmp_path / "frames"
    for name, T in (("FAU_C1", 0.37), ("MFI_A3", 0.37), ("Blank_C4", 0.9)):
        _old(write_h5z(data / name / f"{name}_000_SAXS_CuSource" / _fn(100), dist_m=0.10, T=T))
    proj = _project(tmp_path)
    (proj / "samples.csv").write_text("sample,composition\nFAU,SiO2\n")
    st = lambda **kw: _settings(data, proj, merge=MergeOptions(when="after"), normalise_to="mass",   # noqa: E731
                                sample_table="samples.csv", **kw)
    SaxspointPipeline(st()).run_once()
    sub = lambda n: (proj / "1D" / "SAXS" / "Subtracted" / f"{n}_0001_SAXS_sub.dat").read_text()     # noqa: E731
    assert "from samples.csv row 2 (FAU)" in sub("FAU_C1") and "Units: relative" in sub("MFI_A3")
    ov = overview(st(), ["FAU_C1", "MFI_A3", "Blank_C4"])
    assert ov["missing"] == ["MFI_A3"] and [o["never"] for o in ov["samples"] if o["sample"] == "Blank_C4"] == ["the Blank"]
    time.sleep(0.01)
    (proj / "samples.csv").write_text("sample,composition\nFAU,SiO2\nMFI,SiO2\n")
    os.utime(proj / "samples.csv", (time.time() + 5, time.time() + 5))
    SaxspointPipeline(st()).run_once()                                       # nothing new: only the table changed
    assert "row 3 (MFI)" in sub("MFI_A3")
    SaxspointPipeline(st(composition_by_name={"FAU": "Al2O3"})).run_once()   # the page wins for the same name
    assert "Al2O3" in sub("FAU_C1") and "samples.csv" not in sub("FAU_C1")


def test_names_match_in_any_case():
    from src.reduction.saxspoint.absolute import by_name                     # noqa: PLC0415
    from src.reduction.saxspoint.sample_table import match                   # noqa: PLC0415
    assert by_name("FAU_C1", "", {"fau ": "SiO2"}) == "SiO2" and match("NiFAU_D1", ["fau", "nifau"]) == "nifau"
