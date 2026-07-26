from __future__ import annotations

import enum


class TaskStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    PLANNING = "PLANNING"
    IN_PROGRESS = "IN_PROGRESS"
    WAITING_FOR_TOOL = "WAITING_FOR_TOOL"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    BLOCKED = "BLOCKED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELED = "CANCELED"


TERMINAL_STATUSES = {
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELED,
    TaskStatus.PARTIALLY_COMPLETED,
}

# Deterministic allowed transitions. Anything not listed is rejected by
# TaskService.transition(); this is what stops an agent from jumping straight
# to COMPLETED on its own say-so.
ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.QUEUED: {TaskStatus.PLANNING, TaskStatus.CANCELED, TaskStatus.FAILED},
    TaskStatus.PLANNING: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELED,
        TaskStatus.FAILED,
    },
    TaskStatus.IN_PROGRESS: {
        TaskStatus.WAITING_FOR_TOOL,
        TaskStatus.WAITING_FOR_APPROVAL,
        TaskStatus.BLOCKED,
        TaskStatus.PARTIALLY_COMPLETED,
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELED,
    },
    TaskStatus.WAITING_FOR_TOOL: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
        TaskStatus.FAILED,
        TaskStatus.CANCELED,
    },
    TaskStatus.WAITING_FOR_APPROVAL: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
        TaskStatus.CANCELED,
        TaskStatus.FAILED,
    },
    TaskStatus.BLOCKED: {
        TaskStatus.IN_PROGRESS,
        TaskStatus.PLANNING,
        TaskStatus.CANCELED,
        TaskStatus.FAILED,
    },
    TaskStatus.PARTIALLY_COMPLETED: {TaskStatus.IN_PROGRESS, TaskStatus.CANCELED},
    TaskStatus.COMPLETED: set(),
    TaskStatus.FAILED: {TaskStatus.IN_PROGRESS},
    TaskStatus.CANCELED: set(),
}


class NotificationEventType(str, enum.Enum):
    TASK_STARTED = "TASK_STARTED"
    TASK_PROGRESS = "TASK_PROGRESS"
    TASK_PARTIALLY_COMPLETED = "TASK_PARTIALLY_COMPLETED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_BLOCKED = "TASK_BLOCKED"
    TASK_FAILED = "TASK_FAILED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_EXPIRED = "APPROVAL_EXPIRED"
    SECURITY_ALERT = "SECURITY_ALERT"
    CONNECTION_EXPIRED = "CONNECTION_EXPIRED"
    DAILY_MORNING_BRIEF = "DAILY_MORNING_BRIEF"
    DAILY_EVENING_BRIEF = "DAILY_EVENING_BRIEF"
    WEEKLY_REVIEW = "WEEKLY_REVIEW"
    PORTFOLIO_ALERT = "PORTFOLIO_ALERT"
    CALENDAR_CONFLICT = "CALENDAR_CONFLICT"
    PROJECT_DEPLOYED = "PROJECT_DEPLOYED"
    NEW_BUSINESS_LEADS = "NEW_BUSINESS_LEADS"


class Severity(str, enum.Enum):
    INFO = "INFO"
    NOTICE = "NOTICE"
    ACTION_REQUIRED = "ACTION_REQUIRED"
    URGENT = "URGENT"
    SECURITY = "SECURITY"


# Events that may bypass quiet hours / routine SMS caps (still rate-limited).
ALWAYS_IMMEDIATE_SEVERITIES = {Severity.URGENT, Severity.SECURITY}


class Channel(str, enum.Enum):
    IN_APP = "IN_APP"
    EMAIL = "EMAIL"
    SMS = "SMS"


class DeliveryStatus(str, enum.Enum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    HELD_QUIET_HOURS = "HELD_QUIET_HOURS"
    SUPPRESSED_DUPLICATE = "SUPPRESSED_DUPLICATE"
    SUPPRESSED_RATE_LIMIT = "SUPPRESSED_RATE_LIMIT"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    DEAD_LETTER = "DEAD_LETTER"


class AgentId(str, enum.Enum):
    CHIEF_OF_STAFF = "chief_of_staff"
    PORTFOLIO = "portfolio_agent"
    EMAIL = "email_agent"
    APP_MANAGER = "app_manager_agent"
    CALENDAR = "calendar_agent"
    BUSINESS_DEVELOPMENT = "business_development_agent"


class DestinationType(str, enum.Enum):
    EMAIL = "EMAIL"
    SMS = "SMS"


class DestinationStatus(str, enum.Enum):
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    VERIFIED = "VERIFIED"
    REVOKED = "REVOKED"


class ApprovalStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class RiskLevel(str, enum.Enum):
    LOW = "LOW"
    STANDARD = "STANDARD"
    HIGH = "HIGH"


class ConnectionStatus(str, enum.Enum):
    CONNECTED = "CONNECTED"
    PAUSED = "PAUSED"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"
    NOT_CONNECTED = "NOT_CONNECTED"
