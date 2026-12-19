"""Export all SQLAlchemy ORM models so Alembic Base.metadata registers every table."""

from app.db.models.audit import AuditEventModel
from app.db.models.case import CaseModel, PipelineRunModel, UserModel
from app.db.models.document import DocumentModel, QuarantinedSheetModel
from app.db.models.exception import ExceptionModel, ExceptionResolutionModel
from app.db.models.field import ExtractedFieldModel, FieldCandidateModel
from app.db.models.metric import CalculatedMetricModel
from app.db.models.output import GeneratedOutputModel
from app.db.models.override import CaseInputModel, FieldOverrideModel
from app.db.models.page import DocumentPageModel
from app.db.models.policy import ComplianceTestModel, PolicyVersionModel
from app.db.models.redflag import RedFlagModel
from app.db.models.reference import ReferenceReconciliationModel
from app.db.models.review import (
    AppraisalSnapshotModel,
    CaseVersionModel,
    CommentModel,
)

__all__ = [
    "AppraisalSnapshotModel",
    "AuditEventModel",
    "CalculatedMetricModel",
    "CaseInputModel",
    "CaseModel",
    "CaseVersionModel",
    "CommentModel",
    "ComplianceTestModel",
    "DocumentModel",
    "DocumentPageModel",
    "ExceptionModel",
    "ExceptionResolutionModel",
    "ExtractedFieldModel",
    "FieldCandidateModel",
    "FieldOverrideModel",
    "GeneratedOutputModel",
    "PipelineRunModel",
    "PolicyVersionModel",
    "QuarantinedSheetModel",
    "RedFlagModel",
    "ReferenceReconciliationModel",
    "UserModel",
]
