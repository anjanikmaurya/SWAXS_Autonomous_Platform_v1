"""SAXSdrive protocol files: sample names by holder position, and the planned distances.

Read from the experiment folder (or its parents, up to two levels): ``Samples.xml`` and
``*.Experiment.xml`` (AutomaticExperimentDataSerializable): SamplePositions (Position ->
CustomName) and SddListItem (planned stored distances). Checked on the Ni-zeolite folder:
C1 -> FAU, D1 -> NiFAU, ... The position of a file is its sample_column + sample_row (C + 1).
``*.Protocol.xml`` (ExperimentProtocol) lists what was measured (Series) with T per series.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass
class Protocol:
    names: dict = field(default_factory=dict)        # position -> custom name
    sdd_mm: list = field(default_factory=list)       # planned stored distances (rounded)
    files: list = field(default_factory=list)

    def name_for(self, position: str) -> str | None:
        return self.names.get(position.upper()) if position else None


def _strip(tag: str) -> str:
    return tag.split("}", 1)[-1]


def read_protocol(folder: str | Path, explicit: str | Path | None = None) -> Protocol:
    p = Protocol()
    cands = []
    if explicit:
        cands = [Path(explicit)]
    else:
        f = Path(folder)
        for d in [f, *list(f.parents)[:2]]:              # the nearest folder that has any
            cands = sorted(d.glob("Samples.xml")) + sorted(d.glob("*.Experiment.xml"))
            if cands:
                break
    for c in cands:
        try:
            root = ET.parse(c).getroot()
        except Exception:                                             # noqa: BLE001
            continue
        if _strip(root.tag) != "AutomaticExperimentDataSerializable":
            continue
        p.files.append(str(c))
        for sp in root.iter():
            if _strip(sp.tag) == "SamplePositions":
                pos = name = None
                for ch in sp:
                    if _strip(ch.tag) == "Position":
                        pos = (ch.text or "").strip().upper()
                    elif _strip(ch.tag) == "CustomName":
                        name = (ch.text or "").strip()
                if pos and name:
                    p.names.setdefault(pos, re.sub(r"[^A-Za-z0-9_\-]+", "_", name))
            elif _strip(sp.tag) == "SddListItem":
                for v in sp.iter():
                    if _strip(v.tag) == "Value":
                        try:
                            mm = round(float(v.text) * 1000)
                        except (TypeError, ValueError):
                            continue
                        if mm not in p.sdd_mm:
                            p.sdd_mm.append(mm)
    p.sdd_mm.sort()
    return p
