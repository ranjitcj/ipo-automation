from pathlib import Path
import shutil
import subprocess
import tempfile

class GenerationError(RuntimeError):
    pass

def export_pdf(docx_path, *, soffice=None):
    executable=soffice or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        raise GenerationError("LibreOffice is required for PDF export")
    path=Path(docx_path).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        try:
            subprocess.run([str(executable),"-env:UserInstallation="+(root/"profile").as_uri(),
                "--headless","--convert-to","pdf","--outdir",str(root),str(path)],
                check=True,capture_output=True,timeout=120)
        except (OSError,subprocess.SubprocessError) as exc:
            raise GenerationError("PDF conversion failed") from exc
        result=root/(path.stem+".pdf")
        if not result.exists() or result.stat().st_size == 0:
            raise GenerationError("PDF conversion produced no output")
        target=path.with_suffix(".pdf")
        shutil.copyfile(result,target)
        return target
