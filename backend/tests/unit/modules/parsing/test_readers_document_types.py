"""Tests for Unit 7.8-7.11 document-type specific readers."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.exceptions import Conflict, ExtractionError
from app.db.repositories.case_repo import CaseRepository
from app.db.repositories.page_repo import PageRepository
from app.modules.ingestion.service import register_document
from app.modules.ingestion.snapshots import register_snapshot
from app.modules.ingestion.storage import FileStorage
from app.modules.parsing.readers.anchor_allocation import parse_anchor_allocation
from app.modules.parsing.readers.nse import (
    parse_nse_issue_info,
    parse_post_anchor,
)
from app.modules.parsing.readers.price_band_ad import parse_price_band_ad
from app.modules.parsing.readers.rating_rationale import parse_rating_rationale
from tests.fixtures.ingestion_files import (
    BytesUpload,
    rhp_metadata,
    text_pdf_bytes,
)
from tests.fixtures.pg_db import pg_session


def _case(session, prefix: str):
    return CaseRepository(session).create(
        issuer_name="Tonbo",
        issue_type="MAINBOARD",
        structure="OFS",
        case_id=f"{prefix}-{uuid4()}",
    )


def _index_text(session, doc_id: str, page_text: str):
    PageRepository(session).bulk_insert(
        doc_id,
        [{"pdf_page_no": 1, "text": page_text}],
    )


def test_7_8_t1_parse_anchor_allocation_recomputes_percentages(tmp_path):
    with pg_session() as session:
        case = _case(session, "7_8_T1")
        doc = register_document(
            session,
            case.id,
            BytesUpload("anchor.pdf", text_pdf_bytes("anchor")),
            rhp_metadata(document_type="ANCHOR_LETTER"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Stated anchor shares: 1,000\n"
            "Investor | Schemes | Shares | Amount\n"
            "Axis Mutual Fund | 4 | 400 | 28.00\n"
            "HDFC Life Insurance | 1 | 250 | 17.50\n"
            "Morgan Stanley FPI | 1 | 250 | 17.50\n"
            "Sovereign Wealth Fund | 1 | 100 | 7.00\n"
            "Total | 7 | 1,000 | 70.00\n",
        )
        parsed = parse_anchor_allocation(session, doc.id)
        assert parsed.stated_total == Decimal("1000")
        assert parsed.computed_total == Decimal("1000")
        assert len(parsed.rows) == 4
        assert [r.category for r in parsed.rows] == ["MF", "LIFE_INSURER", "FPI", "OTHER"]
        assert [r.low_confidence for r in parsed.rows] == [False, False, False, True]
        assert [r.pct_of_anchor for r in parsed.rows] == [
            Decimal("40.00"),
            Decimal("25.00"),
            Decimal("25.00"),
            Decimal("10.00"),
        ]


def test_7_8_t2_parse_anchor_allocation_mismatch_raises_conflict(tmp_path):
    with pg_session() as session:
        case = _case(session, "7_8_T2")
        doc = register_document(
            session,
            case.id,
            BytesUpload("anchor.pdf", text_pdf_bytes("anchor mismatch")),
            rhp_metadata(document_type="ANCHOR_LETTER"),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Stated anchor shares: 1,000\n"
            "Axis Mutual Fund | 4 | 400 | 28.00\n",
        )
        with pytest.raises(Conflict) as exc:
            parse_anchor_allocation(session, doc.id)
        assert exc.value.details["code"] == "CONFLICT"


def test_7_9_t1_parse_nse_issue_info_extracts_fields_and_staleness(tmp_path):
    retrieved_at = datetime.now(timezone.utc) - timedelta(hours=2)
    with pg_session() as session:
        case = _case(session, "7_9_T1")
        doc = register_snapshot(
            session,
            case.id,
            BytesUpload("nse_info.pdf", text_pdf_bytes("nse issue")),
            source_label="NSE issue information, page 1",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="NSE_ISSUE_INFO", source_owner="exchange"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Company Name: Tonbo Imaging India Limited\n"
            "Symbol: TONBO\n"
            "Issue Type: Book Building\n"
            "Price Band: Rs. 665 to Rs. 700\n"
            "Face Value: INR 10\n"
            "Bid Lot: 21 Equity Shares\n"
            "Issue Size: 1,21,72,446 Equity Shares\n"
            "Issue Open Date: 14-Oct-2026\n"
            "Issue Close Date: 16-Oct-2026\n"
            "Basis of Allotment Date: 19-Oct-2026\n"
            "Listing Date: 22-Oct-2026\n"
            "QIB | 36,51,733 | 16,43,27,985 | 45.00x\n"
            "NII | 18,25,867 | 3,65,17,340 | 20.00x\n"
            "Retail | 42,60,356 | 2,13,01,780 | 5.00x\n"
            "Total | 97,37,956 | 22,21,47,105 | 22.81x\n",
        )

        info = parse_nse_issue_info(
            session, doc.id, as_of=retrieved_at + timedelta(hours=2)
        )
        assert info.issuer_name == "Tonbo Imaging India Limited"
        assert info.symbol == "TONBO"
        assert info.issue_type == "Book Building"
        assert info.price_band_lower == Decimal("665")
        assert info.price_band_upper == Decimal("700")
        assert info.price_band_status == "verified"
        assert info.face_value == Decimal("10")
        assert info.lot_size == Decimal("21")
        assert info.issue_size_shares == Decimal("12172446")
        assert info.issue_open_date == date(2026, 10, 14)
        assert info.issue_close_date == date(2026, 10, 16)
        assert info.allotment_date == date(2026, 10, 19)
        assert info.listing_date == date(2026, 10, 22)
        assert [s.category for s in info.subscriptions] == ["QIB", "NII", "RII", "TOTAL"]
        assert info.subscriptions[0].multiple == Decimal("45.00")
        assert info.is_stale is False

        stale_info = parse_nse_issue_info(
            session, doc.id, as_of=retrieved_at + timedelta(hours=30)
        )
        assert stale_info.is_stale is True


def test_7_9_t2_parse_nse_issue_info_errors(tmp_path):
    retrieved_at = datetime.now(timezone.utc) - timedelta(hours=1)
    with pg_session() as session:
        case = _case(session, "7_9_T2")
        bad_dates = register_snapshot(
            session,
            case.id,
            BytesUpload("nse_bad.pdf", text_pdf_bytes("bad dates")),
            source_label="NSE",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="NSE_ISSUE_INFO", source_owner="exchange"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            bad_dates.id,
            "Issue Open Date: 16-Oct-2026\nIssue Close Date: 14-Oct-2026\n",
        )
        with pytest.raises(Conflict):
            parse_nse_issue_info(session, bad_dates.id)

        unrelated = register_snapshot(
            session,
            case.id,
            BytesUpload("nse_empty.pdf", text_pdf_bytes("nothing")),
            source_label="NSE",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="NSE_ISSUE_INFO", source_owner="exchange"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(session, unrelated.id, "Unrelated boilerplate header")
        with pytest.raises(ExtractionError):
            parse_nse_issue_info(session, unrelated.id)


def test_7_9_t3_parse_post_anchor_reconciles_and_detects_conflict(tmp_path):
    retrieved_at = datetime.now(timezone.utc) - timedelta(hours=1)
    with pg_session() as session:
        case = _case(session, "7_9_T3")
        doc = register_snapshot(
            session,
            case.id,
            BytesUpload("post_anchor.pdf", text_pdf_bytes("post anchor")),
            source_label="NSE post anchor",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="NSE_POST_ANCHOR", source_owner="exchange"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Issuer Name: Tonbo Imaging India Limited\n"
            "Symbol: TONBO\n"
            "Anchor Price: INR 700\n"
            "Total Anchor Shares: 3,651,733\n"
            "Anchor Allocation Value: INR 255.62 crore\n"
            "QIB (Ex-Anchor) Shares: 2,434,489\n"
            "NII Shares: 1,825,867\n"
            "Retail Shares: 4,260,357\n"
            "Lock-in Shares: 1,825,866\n"
            "Mutual Fund | 1,825,866 | INR 127.81 crore\n"
            "FPI | 1,095,520 | INR 76.69 crore\n"
            "Life Insurance | 730,347 | INR 51.12 crore\n"
            "Total | 3,651,733 | INR 255.62 crore\n",
        )
        post = parse_post_anchor(session, doc.id, as_of=retrieved_at + timedelta(hours=1))
        assert post.anchor_price == Decimal("700")
        assert post.total_anchor_shares == Decimal("3651733")
        assert post.anchor_allocation_value == Decimal("255.62")
        assert post.anchor_allocation_unit == "INR crore"
        assert post.qib_shares_ex_anchor == Decimal("2434489")
        assert post.lock_in_shares == Decimal("1825866")
        assert [r.category for r in post.category_rows] == ["MF", "FPI", "LIFE_INSURER"]
        assert post.category_rows[0].pct_of_anchor == Decimal("50.00")

        bad_doc = register_snapshot(
            session,
            case.id,
            BytesUpload("post_anchor_bad.pdf", text_pdf_bytes("bad post anchor")),
            source_label="NSE post anchor",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="NSE_POST_ANCHOR", source_owner="exchange"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            bad_doc.id,
            "Total Anchor Shares: 3,651,733\nMutual Fund | 1,000,000 | 70.00\n",
        )
        with pytest.raises(Conflict) as exc:
            parse_post_anchor(session, bad_doc.id)
        assert exc.value.details["code"] == "CONFLICT"


def test_7_10_t1_parse_price_band_ad_verified_and_placeholder(tmp_path):
    retrieved_at = datetime.now(timezone.utc) - timedelta(hours=1)
    with pg_session() as session:
        case = _case(session, "7_10_T1")
        doc = register_snapshot(
            session,
            case.id,
            BytesUpload("price_band.pdf", text_pdf_bytes("price band")),
            source_label="Financial Express Price Band Ad",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="PRICE_BAND_AD", source_owner="issuer"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Issuer Name: Tonbo Imaging India Limited\n"
            "Price Band: ₹665 to ₹700\n"
            "Face Value: Rs. 10\n"
            "Bid Lot: 21\n"
            "Fresh Issue: INR 300.00 crore\n"
            "Offer for Sale: INR 552.07 crore\n"
            "Total Issue Size: INR 852.07 crore\n"
            "Anchor Bidding Date: 13-Oct-2026\n"
            "Issue Open Date: 14-Oct-2026\n"
            "Issue Close Date: 16-Oct-2026\n",
        )
        ad = parse_price_band_ad(session, doc.id, as_of=retrieved_at + timedelta(hours=1))
        assert ad.price_band_lower == Decimal("665")
        assert ad.price_band_upper == Decimal("700")
        assert ad.price_band_status == "verified"
        assert ad.lot_size == Decimal("21")
        assert ad.fresh_issue_amount == Decimal("300.00")
        assert ad.ofs_amount == Decimal("552.07")
        assert ad.total_issue_amount if hasattr(ad, "total_issue_amount") else ad.total_issue_size == Decimal("852.07")
        assert ad.anchor_bidding_date == date(2026, 10, 13)

        pending_doc = register_snapshot(
            session,
            case.id,
            BytesUpload("price_band_tbd.pdf", text_pdf_bytes("price band tbd")),
            source_label="RHP cover",
            retrieved_at=retrieved_at,
            actor="analyst-1",
            metadata=rhp_metadata(
                document_type="PRICE_BAND_AD", source_owner="issuer"
            ),
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            pending_doc.id,
            "Price Band: [*]\nBid Lot: 21\n",
        )
        pending = parse_price_band_ad(session, pending_doc.id)
        assert pending.price_band_lower is None
        assert pending.price_band_upper is None
        assert pending.price_band_status == "not_yet_determined"


def test_7_11_t1_parse_rating_rationale_respects_license_guard(tmp_path):
    with pg_session() as session:
        case = _case(session, "7_11_T1")
        doc = register_document(
            session,
            case.id,
            BytesUpload("rating.pdf", text_pdf_bytes("rating")),
            rhp_metadata(
                document_type="RATING_RATIONALE",
                source_owner="approved public provider",
                license_restricted=True,
                confidentiality="RESTRICTED",
            ),
            actor="analyst-1",
            storage=FileStorage(tmp_path),
        ).document
        _index_text(
            session,
            doc.id,
            "Rating Agency: CRISIL Ratings Limited\n"
            "Rating Date: 18-Sep-2026\n"
            "Issuer Rating: CRISIL A+/Stable\n"
            "Action: Reaffirmed\n"
            "Detailed copyrighted rationale paragraph that must not be exported.",
        )

        parsed = parse_rating_rationale(session, doc.id)
        assert parsed.agency == "CRISIL"
        assert parsed.rating == "A+"
        assert parsed.outlook == "Stable"
        assert parsed.action == "Reaffirmed"
        assert parsed.rating_date == date(2026, 9, 18)
        assert parsed.rating_kind == "issuer_long_term"
        assert parsed.source_page == 1
        assert parsed.licensed is True
        assert parsed.raw_text is None
