"""Recalculate a temporary copy with LibreOffice and inspect formula results."""
from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess
from decimal import Decimal
import tempfile
from openpyxl import load_workbook
from app.core.numeric import within_tolerance

@dataclass(frozen=True)
class Mismatch:
    sheet: str
    cell: str
    expected: object
    actual: object

@dataclass
class Verification:
    status: str
    mismatches: list

def verify_workbook(path, metrics=None, *, soffice=None):
    executable = soffice or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        return Verification("SKIPPED", [])
    path = Path(path).resolve()
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        out=root/"converted"
        out.mkdir()
        subprocess.run([str(executable), "-env:UserInstallation=" + (root/"profile").as_uri(),
                        "--headless","--convert-to","xlsx","--outdir",str(out),str(path)],
                        check=True, capture_output=True, timeout=120)
        result=out/path.name
        if not result.exists():
            return Verification("FAILED", [Mismatch("", "", "recalculated file", None)])
        wb=load_workbook(result, data_only=True)
        mismatches=[]
        for ws in wb:
            for row in ws:
                for cell in row:
                    if cell.data_type == "e":
                        mismatches.append(Mismatch(ws.title,cell.coordinate,"no Excel error",cell.value))
        for key, expected in (metrics or {}).items():
            sheet, address = key
            actual=wb[sheet][address].value
            try:
                ok = within_tolerance(Decimal(str(actual)), Decimal(str(expected)), Decimal("0.01"))
            except (TypeError, ValueError, ArithmeticError):
                ok = False
            if not ok:
                mismatches.append(Mismatch(sheet,address,expected,actual))
        wb.close()
        return Verification("PASS" if not mismatches else "FAILED",mismatches)
