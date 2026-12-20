"""Cache spreadsheet formula results with LibreOffice when available."""
from pathlib import Path
import logging
import shutil
import subprocess
import tempfile
from openpyxl import load_workbook

logger = logging.getLogger(__name__)


def cache_formula_results(path, *, executable=None):
    executable = executable or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        return "UNAVAILABLE"
    path = Path(path).resolve()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "converted"
            out.mkdir()
            subprocess.run([str(executable), "-env:UserInstallation=" + (root / "profile").as_uri(),
                "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(path)],
                check=True, capture_output=True, timeout=90)
            result = out / path.name
            if not result.exists():
                return "FAILED"
            original = load_workbook(path)
            converted = load_workbook(result)
            valid = original.sheetnames == converted.sheetnames and set(original.defined_names) <= set(converted.defined_names)
            formulas = [(ws.title, c.coordinate) for ws in original for row in ws for c in row if c.data_type == "f"]
            valid = valid and all(converted[s][a].data_type == "f" for s, a in formulas)
            original.close()
            converted.close()
            if not valid:
                return "FAILED"
            cached = load_workbook(result, data_only=True)
            valid = not any(c.data_type == "e" for ws in cached for row in ws for c in row)
            cached.close()
            if not valid:
                return "FAILED"
            shutil.copyfile(result, path)
            return "CACHED"
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        logger.warning("Workbook formula caching failed", exc_info=True)
        return "FAILED"
