from datetime import date, datetime
from decimal import Decimal
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from typing import Literal

class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class DocumentOut(Record):
    id: str
    file_name: str
    doc_type: str
    document_kind: str | None
    version_date: date
    confidentiality: str
    sha256: str
    size: int
    retrieved_at: datetime | None
    source_label: str | None
    reference_only: bool
    source_owner: str
    source_url_text: str | None = None
    removed: bool = False

class UploadOut(BaseModel):
    document: DocumentOut
    duplicate: bool

class FieldOut(Record):
    id: str
    field_key: str
    value_numeric: Decimal | None
    value_text: str | None
    unit: str
    period_label: str
    basis: str
    document_id: str | None
    page_no: int | None
    validation_status: str
    confidence: Decimal
    can_undo_verification: bool = False

class EvidenceOut(BaseModel):
    field: FieldOut
    excerpt: str | None
    bbox: dict | None
    image_url: str | None

class MetricOut(Record):
    id: str
    formula_id: str
    formula_text: str
    period_label: str
    result: Decimal | None
    unit: str
    status: str
    reason_code: str | None
    inputs_json: list

class PolicyOut(Record):
    id: str
    rule_id: str
    clause_ref: str
    policy_page: int
    threshold_text: str | None
    actual_text: str | None
    status: str
    reason: str
    input_lineage_json: list

class ExceptionOut(Record):
    id: str
    type: str
    severity: str | None
    materiality: str | None
    field_key: str
    period_label: str
    message: str
    details_json: dict
    source_refs_json: list
    status: str

class FlagOut(Record):
    rule_id: str
    status: str
    title: str
    description: str
    value: Decimal | None
    unit: str | None
    period: str
    source_refs: tuple

class AnchorOut(Record):
    status: str
    categories: tuple
    top_five_percent: Decimal | None
    scheme_counts: tuple
    reservation_checks: tuple
    expiry_30: date | str
    expiry_90: date | str
    source_document_id: str | None
    reservation_basis: str

class ReconOut(Record):
    metric: str
    period_label: str
    system_value: Decimal | None
    reference_value: Decimal | None
    difference: Decimal | None
    status: str
    unit: str | None
    reference_unit: str | None
    system_refs: list
    reference_refs: list
    reference_validated: bool

class FieldVerification(BaseModel):
    reason: str = Field(default="Reviewer confirmed value against cited source.", min_length=10)
    reviewer: str = Field(min_length=1)


class VerificationUndo(BaseModel):
    reviewer: str = Field(min_length=1)


class Correction(BaseModel):
    new_value: str
    unit: str = Field(min_length=1)
    reason: str = Field(min_length=10)
    reviewer: str = Field(min_length=1)

class Resolution(BaseModel):
    selected_value: str
    selected_source: str | None = None
    reason: str = Field(min_length=10)
    reviewer: str = Field(min_length=1)
    manual: bool = False

class CommentIn(BaseModel):
    case_id: str
    entity: str
    entity_id: str
    text: str = Field(min_length=1)
    reviewer: str = Field(min_length=1)

class InputsIn(BaseModel):
    reviewer: str = Field(min_length=1)
    inputs: dict[str, dict[str, Any]]

class ApprovalIn(BaseModel):
    reviewer: str = Field(min_length=1)
    version: int = Field(ge=1)
    formula_version: str
    policy_hash: str
    template_version: str
    model_versions: dict
    acknowledgements: dict[str, str] = Field(default_factory=dict)

class AcknowledgementsIn(BaseModel):
    reviewer: str = Field(min_length=1)
    version: int = Field(ge=1)
    acknowledgements: dict[str, str] = Field(default_factory=dict)

class RegenerateIn(BaseModel):
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)

class OutputOut(Record):
    id: str
    version_no: int
    output_type: str
    sha256: str
    partial: bool

class VersionOut(Record):
    version_no: int
    reason: str
    created_by: str
    locked: bool

class InputOut(Record):
    input_key: str
    value_numeric: Decimal | None
    value_json: Any
    unit: str
    user_id: str
    version: int

class SnapshotOut(Record):
    id: str
    version_no: int
    approved_by: str
    approved_at: datetime



class InputsResult(BaseModel):
    inputs: list[InputOut]
    unblocked: list[str]


class DocumentDetailsCorrection(BaseModel):
    version_date: date
    source_owner: Literal["issuer", "exchange", "internal policy owner", "approved public provider"]
    confidentiality: Literal["PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]
    retrieved_at: AwareDatetime | None = None
    source_label: str | None = None
    source_url_text: str | None = None
    reviewer: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=10)

class DocumentLifecycleIn(BaseModel):
    reviewer: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=10)
