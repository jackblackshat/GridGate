"""Recalculate an .xlsx with headless LibreOffice and write the result to a new file.

Usage: python scripts/recalc_xlsx.py input.xlsx output.xlsx

LibreOffice is told to always recalculate on load, then converts back to xlsx so
cached values are stored. Used by tests to compare workbook formulas with the
Python engine. Requires `soffice` on PATH.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Profile setting: always recalculate OOXML files on load.
# ruff: noqa: E501
_REGISTRY = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema">
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="OOXMLRecalcMode" oor:op="fuse"><value>0</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Formula/Load"><prop oor:name="ODFRecalcMode" oor:op="fuse"><value>0</value></prop></item>
</oor:items>
"""


def soffice_path() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def recalc(src: Path, dst: Path, timeout: int = 300) -> None:
    exe = soffice_path()
    if not exe:
        raise RuntimeError("LibreOffice (soffice) not found")
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp) / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user" / "registrymodifications.xcu").write_text(_REGISTRY)
        out = Path(tmp) / "out"
        out.mkdir()
        inp = Path(tmp) / "in.xlsx"
        shutil.copy(src, inp)
        subprocess.run(
            [exe, f"-env:UserInstallation=file://{profile}", "--headless", "--norestore",
             "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", str(out), str(inp)],
            check=True, capture_output=True, timeout=timeout,
        )
        shutil.copy(out / "in.xlsx", dst)


if __name__ == "__main__":
    recalc(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"Recalculated {sys.argv[1]} -> {sys.argv[2]}")
