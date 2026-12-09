"""SAXSpoint 700 reader and naming (src/reduction/saxspoint)."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from saxspoint_fixture import write_h5z, ROWS, COLS  # noqa: E402

from src.reduction.saxspoint import (read_measurement, ReadError, parse_path, is_standard,  # noqa: E402
                                     is_excluded)
from src.reduction.saxspoint.naming import detector_of  # noqa: E402

FN = "20261029_NizeolitesSWAXS_Cu_BSNi3mm_SDD1598mm_Pano11_frames.h5z"


def test_reads_every_field_and_never_changes_the_file(tmp_path):
    p = write_h5z(tmp_path / "FAU_C1" / "FAU_C1_000_SAXS_CuSource" / FN, beam_rc=(20.0, 50.0), T=0.37)
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    m = read_measurement(p)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before
    assert not list(p.parent.glob("*.h5"))                  # nothing unpacked next to it
    assert m.frames.shape == (2, ROWS, COLS)
    assert m.source == "Cu" and m.wavelength_m == pytest.approx(1.5418e-10)
    assert m.transmittance == pytest.approx(0.37) and m.i_exit / m.i0 == pytest.approx(0.37)
    assert m.beam_centre_px == pytest.approx((20.0, 50.0))
    assert m.sample_name_field == "NizeolitesSWAXS"          # UTF-16 decoded
    assert m.all_corrections_applied
    assert m.absorber_attenuation == 57.0


def test_invalid_pixels_are_masked_and_nan(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN, bad_pixel=(5, 5)))
    assert m.pixel_mask[5, 5] and np.isnan(m.frames[:, 5, 5]).all()
    assert m.pixel_mask.sum() == 1


def test_beam_images_are_flipped_to_match_the_data(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN, beam_rc=(20.0, 50.0)))
    r, c = np.unravel_index(np.nanargmax(m.direct_beam), m.direct_beam.shape)
    assert (r, c) == (20, 50)


def test_header_only_read_skips_images(tmp_path):
    m = read_measurement(write_h5z(tmp_path / FN), images=False)
    assert m.frames.shape[0] == 0 and m.direct_beam is None and m.i0 > 0


def test_corrections_not_applied_are_reported(tmp_path):
    assert not read_measurement(write_h5z(tmp_path / FN, applied=0)).all_corrections_applied


def test_bad_files_raise_read_error(tmp_path):
    with pytest.raises(ReadError):
        read_measurement(tmp_path / "missing.h5z")
    junk = tmp_path / "junk_frames.h5z"
    junk.write_bytes(b"not a zip")
    with pytest.raises(ReadError):
        read_measurement(junk)


def test_names_come_from_the_measurement_folder():
    i = parse_path("frames/FAU_C1/FAU_C1_000_SAXS_CuSource/" + FN)
    assert (i.sample, i.config, i.source, i.sdd_mm, i.tile) == ("FAU_C1", "SAXS", "Cu", 1598, "11")
    b = parse_path("frames/Blank/Blank_C4_0011_ExtremeWAXS_MoSource/"
                   "20261030_NizeolitesSWAXS_Mo_BSNi3mm_SDD59mm_Pano00_frames_0011.h5z")
    assert (b.sample, b.config, b.source, b.sdd_mm, b.tile_rc) == ("Blank_C4", "ExtremeWAXS", "Mo", 59, (0, 0))


def test_a_repeat_in_a_subfolder_is_its_own_measurement():
    a = parse_path("frames/Blank/Blank_C4_0011_SAXS_CuSource/" + FN)
    b = parse_path("frames/Blank/Blank_C4_0011_SAXS_CuSource/2nd measurement/" + FN)
    assert b.sample == "Blank_C4" and b.repeat == "2nd measurement"
    assert a.measurement_key != b.measurement_key


def test_without_a_measurement_folder_the_experiment_name_is_used():
    assert parse_path("somewhere/" + FN).sample == "NizeolitesSWAXS"
    assert parse_path("x/not_a_saxsdrive_file.h5z") is None


def test_standards_and_excludes():
    assert is_standard("frames/Lab6/20261104_Lab6_Cu_BSNi3mm_SDD478mm_frames.h5z")
    assert is_standard("AgBeh/" + FN)
    assert not is_standard("frames/FAU_C1/FAU_C1_000_SAXS_CuSource/" + FN)
    assert is_excluded("FAU_SAXS_1D_SelectedFiles_merge_1D.dat")
    assert is_excluded("Processed_averaged_frames.h5z")
    assert not is_excluded(FN)


def test_output_tree_per_configuration():
    assert detector_of("SAXS", 1598) == "SAXS"
    assert detector_of("ExtremeWAXS", 59) == "WAXS"
    assert detector_of("", 1598) == "SAXS" and detector_of("", 478) == "WAXS"


def test_names_from_other_setups_are_read():
    from src.reduction.saxspoint.naming import parse_path  # noqa: PLC0415
    # no experiment name in the file, a configuration with a digit, another source
    f = parse_path("/d/frames/PS_beads/PS_beads_002_MAXS2_AgSource/20261201_Ag_BSW1mm_SDD800mm_Pano11_frames.h5z")
    assert (f.sample, f.config, f.source, f.sdd_mm, f.tile) == ("PS_beads", "MAXS2", "Ag", 800, "11")
    # no folder and no experiment name: it cannot be named, so it is not taken
    assert parse_path("/d/frames/20261029_Cu_BSNi3mm_SDD98mm_Pano22_frames.h5z") is None
    assert parse_path("/d/frames/x/20261029_Exp_Cu_BSNi3mm_SDD98mm_frames.h5z").sample == "Exp"


def test_other_sources_are_named_from_the_wavelength():
    from src.reduction.saxspoint.reader import source_of  # noqa: PLC0415
    assert [source_of(w * 1e-9) for w in (0.15418, 0.07107, 0.05594, 0.13414, 0.2291)] == ["Cu", "Mo", "Ag", "Ga", "Cr"]
