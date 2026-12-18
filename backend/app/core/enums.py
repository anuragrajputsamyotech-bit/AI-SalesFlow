from enum import StrEnum


class CompanySize(StrEnum):
    """Supported company size segments for CRM accounts."""

    STARTUP = "startup"
    SMALL = "small"
    MEDIUM = "medium"
    ENTERPRISE = "enterprise"


class LeadStatus(StrEnum):
    """Lifecycle stages for a sales lead."""

    NEW = "new"
    RESEARCHING = "researching"
    QUALIFIED = "qualified"
    OUTREACH_PENDING_APPROVAL = "outreach_pending_approval"
    CONTACTED = "contacted"
    REPLIED = "replied"
    INTERESTED = "interested"
    MEETING_SCHEDULED = "meeting_scheduled"
    PROPOSAL_SENT = "proposal_sent"
    WON = "won"
    LOST = "lost"
    DISQUALIFIED = "disqualified"


class LeadPriority(StrEnum):
    """Sales prioritization levels for leads."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class LeadSource(StrEnum):
    """Acquisition channels for incoming or prospected leads."""

    INBOUND_WEBSITE = "inbound_website"
    REFERRAL = "referral"
    LINKEDIN = "linkedin"
    COLD_OUTREACH = "cold_outreach"
    UPWORK_CLUTCH = "upwork_clutch"
    PARTNER = "partner"
    OTHER = "other"


class LeadActivityType(StrEnum):
    """Audit and interaction event types recorded on a lead timeline."""

    LEAD_CREATED = "lead_created"
    LEAD_UPDATED = "lead_updated"
    STATUS_CHANGED = "status_changed"
    ASSIGNMENT_CHANGED = "assignment_changed"
    LEAD_ARCHIVED = "lead_archived"
    NOTE = "note"
    CALL = "call"
    EMAIL_LOGGED = "email_logged"
    WHATSAPP_LOGGED = "whatsapp_logged"
    MEETING = "meeting"
    FOLLOW_UP = "follow_up"
