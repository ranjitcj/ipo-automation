"""R-18 verification tests for Docker image and headless LibreOffice (`soffice`)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DOCKERFILE = REPO_ROOT / "backend" / "Dockerfile"
COMPOSE_FILE = REPO_ROOT / "docker-compose.yml"


def _docker_daemon_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _ensure_backend_image() -> str:
    build = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "build", "backend"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    if build.returncode != 0:
        pytest.fail(
            f"docker compose build backend failed:\n{build.stdout}\n{build.stderr}"
        )
    return "ipo-automation-backend"


@pytest.fixture(scope="module")
def built_backend_container() -> str:
    if not _docker_daemon_available():
        pytest.skip("Docker daemon is not running on this host")
    return _ensure_backend_image()


def test_r18_dockerfile_and_compose_include_libreoffice_and_backend():
    dockerfile_text = BACKEND_DOCKERFILE.read_text(encoding="utf-8")
    compose_text = COMPOSE_FILE.read_text(encoding="utf-8")

    assert "libreoffice-writer" in dockerfile_text
    assert "libreoffice-calc" in dockerfile_text
    assert "fonts-dejavu-core" in dockerfile_text
    assert "uvicorn" in dockerfile_text
    assert "backend:" in compose_text
    assert "dockerfile: Dockerfile" in compose_text
    assert "STORAGE_ROOT: /app/storage" in compose_text


def test_r18_soffice_version_succeeds_in_container(built_backend_container: str):
    proc = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "soffice",
            "--version",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "LibreOffice" in proc.stdout


def test_r18_sample_docx_converts_to_pdf_with_pages(built_backend_container: str):
    script = (
        "import subprocess, tempfile; "
        "from pathlib import Path; "
        "import docx, pymupdf; "
        "tmp = Path(tempfile.mkdtemp()); "
        "src = tmp / 'sample.docx'; "
        "doc = docx.Document(); "
        "doc.add_paragraph('UC2 R-18 LibreOffice PDF test'); "
        "doc.save(src); "
        "subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', str(tmp), str(src)], check=True); "
        "pdf_doc = pymupdf.open(str(tmp / 'sample.pdf')); "
        "assert pdf_doc.page_count > 0, f'Expected > 0 pages, got {pdf_doc.page_count}'; "
        "print(f'PDF_PAGES={pdf_doc.page_count}')"
    )
    proc = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "python",
            "-c",
            script,
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    assert "PDF_PAGES=" in proc.stdout


def test_r18_sample_xlsx_recalculates_formula_cell(built_backend_container: str):
    script = (
        "import subprocess, tempfile; "
        "from pathlib import Path; "
        "import openpyxl; "
        "tmp = Path(tempfile.mkdtemp()); "
        "src_dir = tmp / 'in'; out_dir = tmp / 'out'; "
        "src_dir.mkdir(); out_dir.mkdir(); "
        "src = src_dir / 'sample.xlsx'; "
        "wb = openpyxl.Workbook(); ws = wb.active; "
        "ws['A1'] = 15; ws['B1'] = 27; ws['C1'] = '=A1+B1'; "
        "wb.save(src); "
        "subprocess.run(['soffice', '--headless', '--convert-to', 'xlsx', '--outdir', str(out_dir), str(src)], check=True); "
        "recalc = openpyxl.load_workbook(out_dir / 'sample.xlsx', data_only=True); "
        "val = recalc.active['C1'].value; "
        "assert val == 42, f'Expected 42, got {val}'; "
        "print(f'RECALC_VAL={val}')"
    )
    proc = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "run",
            "--rm",
            "--no-deps",
            "backend",
            "python",
            "-c",
            script,
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    assert "RECALC_VAL=42" in proc.stdout
