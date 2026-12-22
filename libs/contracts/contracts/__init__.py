"""Общие DTO HTTP-контрактов: импортируются core-api, ботом и адаптером."""
from .alerts import AlertDTO, RuleDTO, RuleUpsert
from .announcements import (
    ANNOUNCEMENT_MAX_TEXT,
    AnnouncementCreate,
    AnnouncementDTO,
    render_announcement,
    telegram_length,
)
from .cars import (
    CarCreate,
    CarUpdate,
    CarDTO,
    CarOverviewDTO,
    CarStateDTO,
    TrackerDTO,
    TrackerUpsert,
)
from .commands import CommandDTO, CommandRequest, CommandResult
from .common import DTO, Problem, Role
from .documents import (
    DOCUMENT_MAX_FILE_ID,
    DOCUMENT_MAX_FILE_NAME,
    DOCUMENT_MAX_TITLE,
    DocumentCreate,
    DocumentPatch,
    DocumentDTO,
)
from .drivers import (
    DriverCarTotalDTO,
    DriverDTO,
    DriverOverviewDTO,
    DriverRegister,
    DriverUpdate,
    PhotoScheduleUpdate,
    DRIVER_DOC_KINDS,
    DriverDocumentDTO,
    DriverDocumentSubmit,
    AccessSectionDTO,
    AdminUserDTO,
    AdminUsersDTO,
    AdminUserSave,
    DriverStatsDTO,
    DriverWithStats,
    InvitationDTO,
    InviteCheckDTO,
    MeDTO,
)
from .fleet import (
    FineCreate,
    FineUpdate,
    FineDTO,
    FineLiveDTO,
    FineImportItem,
    FineImportResult,
    MaintenanceDTO,
    MaintenanceUpsert,
    PeriodicTaskDTO,
    PeriodicTaskPatch,
    PeriodicTaskUpsert,
    TaskRunDTO,
)
from .payments import (
    CarPaymentDTO,
    CashPaymentCreate,
    PaymentAdminDTO,
    PaymentUpdate,
    RecalcResultDTO,
    PaymentCreate,
    PaymentDTO,
    PaymentResult,
    RecognizedReceiptDTO,
    ScheduleChangeDTO,
)
from .photo import (
    PHOTO_COMMENT_MAX,
    PhotoInspectionCreate,
    PhotoInspectionDTO,
    PhotoInspectionResult,
    PhotoStatusDTO,
)
from .reports import (
    AdminDigest,
    AssistantAnswer,
    AssistantQuery,
    AssistantTurn,
    CarDriverRow,
    CarTotalRow,
    TodayPaymentRow,
    DriverNotice,
    DriverNoticePlan,
    DriverTotalRow,
    OutboundMessageDTO,
    ReminderItem,
    ReminderMark,
    ReminderPlanDTO,
    UpcomingRow,
)
from .schedules import (
    DuePostpone,
    ScheduleDTO,
    ScheduleStatusDTO,
    ScheduleUpsert,
    ScheduleWithStatus,
)
from .telemetry import TelemetryBatchResult, TelemetryPoint

__all__ = [
    "DTO", "Problem", "Role",
    "CarDTO", "CarCreate", "CarUpdate", "CarOverviewDTO", "CarStateDTO", "TrackerDTO", "TrackerUpsert",
    "DriverDTO", "DriverOverviewDTO", "DriverStatsDTO", "DriverCarTotalDTO", "DriverWithStats", "DriverRegister", "DriverUpdate", "PhotoScheduleUpdate", "DRIVER_DOC_KINDS", "DriverDocumentDTO", "DriverDocumentSubmit",
    "AccessSectionDTO", "AdminUserDTO", "AdminUsersDTO", "AdminUserSave",
    "MeDTO", "InvitationDTO", "InviteCheckDTO",
    "ScheduleDTO", "ScheduleStatusDTO", "ScheduleWithStatus", "ScheduleUpsert", "DuePostpone", "ScheduleChangeDTO",
    "PaymentDTO", "CarPaymentDTO", "PaymentAdminDTO", "PaymentUpdate", "RecalcResultDTO", "PaymentCreate", "CashPaymentCreate", "PaymentResult", "RecognizedReceiptDTO",
    "CarDriverRow", "UpcomingRow", "DriverTotalRow", "CarTotalRow", "TodayPaymentRow",
    "ReminderItem", "ReminderPlanDTO", "ReminderMark",
    "DriverNotice", "DriverNoticePlan", "AdminDigest", "OutboundMessageDTO",
    "AssistantQuery", "AssistantAnswer", "AssistantTurn",
    "TelemetryPoint", "TelemetryBatchResult",
    "CommandRequest", "CommandDTO", "CommandResult",
    "RuleDTO", "RuleUpsert", "AlertDTO",
    "FineDTO", "FineLiveDTO", "FineCreate", "FineUpdate", "FineImportItem", "FineImportResult",
    "MaintenanceDTO", "MaintenanceUpsert",
    "PeriodicTaskDTO", "PeriodicTaskUpsert", "PeriodicTaskPatch", "TaskRunDTO",
    "AnnouncementCreate", "AnnouncementDTO",
    "ANNOUNCEMENT_MAX_TEXT", "render_announcement", "telegram_length",
    "DocumentCreate", "DocumentDTO", "DocumentPatch", "DOCUMENT_MAX_TITLE",
    "DOCUMENT_MAX_FILE_NAME", "DOCUMENT_MAX_FILE_ID",
    "PhotoInspectionCreate", "PhotoInspectionDTO", "PhotoInspectionResult", "PhotoStatusDTO",
    "PHOTO_COMMENT_MAX",
]
