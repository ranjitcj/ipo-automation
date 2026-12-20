"""Unit tests for 7.1-7.4 PDF text layer extraction, scanned detection, and page rendering."""

from types import SimpleNamespace

import pymupdf
import pytest

from app.core.exceptions import ExtractionError, NotFound, ValidationFailed
from app.modules.parsing.ocr import ocr_page, render_page_image
from app.modules.parsing.pdf_text import (
    PageText,
    extract_page_texts,
    find_scanned_pages,
)


def _make_pdf(path, pages: list[str], *, encrypt_password: str | None = None):
    doc = pymupdf.open()
    for content in pages:
        page = doc.new_page()
        if content:
            page.insert_text((72, 72), content)
    if encrypt_password:
        doc.save(
            str(path),
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        doc.save(str(path))
    doc.close()


def test_7_1_t1_extract_page_texts_and_printed_labels(tmp_path):
    pdf_path = tmp_path / "rhp.pdf"
    _make_pdf(
        pdf_path,
        [
            "Summary of Financial Information\nRevenue 362.64\nPage 1 of 3",
            "Objects of the Offer\nCapital expenditure\n- 14 -",
            "Basis for Offer Price\n005",
        ],
    )
    pages = extract_page_texts(SimpleNamespace(storage_path=str(pdf_path)))
    assert len(pages) == 3
    assert [p.pdf_page_no for p in pages] == [1, 2, 3]
    assert [p.printed_page_label for p in pages] == ["1", "14", "5"]
    assert all(p.has_text_layer for p in pages)
    assert all(p.char_count > 10 for p in pages)


def test_7_1_t2_missing_corrupt_and_encrypted_pdfs_raise_extraction_error(tmp_path):
    with pytest.raises(ExtractionError):
        extract_page_texts(SimpleNamespace(storage_path=None))

    bad_path = tmp_path / "corrupt.pdf"
    bad_path.write_bytes(b"%PDF-1.4\ntruncated")
    with pytest.raises(ExtractionError):
        extract_page_texts(SimpleNamespace(storage_path=str(bad_path)))

    enc_path = tmp_path / "encrypted.pdf"
    _make_pdf(enc_path, ["Secret content"], encrypt_password="secret")
    with pytest.raises(ExtractionError) as exc:
        extract_page_texts(SimpleNamespace(storage_path=str(enc_path)))
    assert exc.value.details.get("encrypted") is True


def test_7_2_t1_find_scanned_pages_detects_short_and_non_word_pages():
    pages = [
        PageText(
            pdf_page_no=1,
            printed_page_label="1",
            text="This page contains detailed narrative text exceeding forty characters.",
            char_count=70,
            has_text_layer=True,
        ),
        PageText(
            pdf_page_no=2,
            printed_page_label=None,
            text="",
            char_count=0,
            has_text_layer=False,
        ),
        PageText(
            pdf_page_no=3,
            printed_page_label="3",
            text="Short text",
            char_count=10,
            has_text_layer=True,
        ),
        PageText(
            pdf_page_no=4,
            printed_page_label=None,
            text="---- .... ____ !!!! ---- .... ____ !!!! ---- ....",
            char_count=49,
            has_text_layer=True,
        ),
    ]
    assert find_scanned_pages(pages, min_chars=40) == [2, 3, 4]


def test_7_3_t1_render_page_image_full_and_clipped(tmp_path):
    pdf_path = tmp_path / "render.pdf"
    _make_pdf(pdf_path, ["Page one render test"])
    doc = SimpleNamespace(id="doc-render-1", storage_path=str(pdf_path))

    full_img = render_page_image(doc, 1, 150, image_root=tmp_path)
    assert full_img.is_file()
    assert full_img.name == "doc-render-1_p1_full.png"
    assert full_img.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    clip_img = render_page_image(
        doc, 1, 150, clip=(50.0, 50.0, 250.0, 150.0), image_root=tmp_path
    )
    assert clip_img.is_file()
    assert clip_img.name == "doc-render-1_p1_clip.png"
    assert clip_img.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    with pytest.raises(NotFound):
        render_page_image(doc, 0, 150, image_root=tmp_path)
    with pytest.raises(NotFound):
        render_page_image(doc, 2, 150, image_root=tmp_path)
    with pytest.raises(ValidationFailed):
        render_page_image(doc, 1, 0, image_root=tmp_path)


def test_7_4_t1_ocr_page_handles_missing_and_available_engine(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr("shutil.which", lambda _: None)
    with pytest.raises(ExtractionError) as exc:
        ocr_page(SimpleNamespace(id="doc-1"), 1)
    assert exc.value.details.get("ocr_unavailable") is True
    assert exc.value.details.get("page_no") == 1

    path = tmp_path / "scan.pdf"
    _make_pdf(path, [""])
    tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "5\t1\t1\t1\t1\t1\t10\t20\t30\t40\t95\tRevenue\n"
           "5\t1\t1\t1\t1\t2\t45\t20\t20\t40\t90\t100\n")
    monkeypatch.setattr("shutil.which", lambda _: "tesseract")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(stdout=tsv.encode("utf-8")))
    result = ocr_page(SimpleNamespace(storage_path=str(path)), 1)
    assert result.text == "Revenue 100"
    assert len(result.words) == 2
    assert str(result.mean_conf) == "0.925"
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("tesseract", 90)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(ExtractionError) as exc:
        ocr_page(SimpleNamespace(storage_path=str(path)), 1)
    assert exc.value.details.get("ocr_failed") is True
