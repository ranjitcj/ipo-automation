from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict

Stage = Literal["INGEST","PARSE","EXTRACT","VALIDATE","CALCULATE","POLICY","REG_CHECK","GENERATE","REVIEW"]

class CaseCreate(BaseModel):
    issuer_name: str
    issue_type: Literal["IPO"] = "IPO"
    structure: Literal["OFS","FRESH","BOTH"]
    regime: Literal["MAINBOARD","SME"] = "MAINBOARD"
    reference_date: date | None = None

class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    issuer_name: str
    issue_type: str
    structure: str
    regime: str
    current_version: int
    approval_status: str
    automated_conclusion_allowed: bool
    latest_run: str | None = None
    reference_date: date | None = None
    created_at: datetime | None = None

class RunCreate(BaseModel):
    from_stage: Stage | None = None

class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    case_id: str
    from_stage: str | None
    status: str
    stage_statuses: dict
    error_id: str | None = None
