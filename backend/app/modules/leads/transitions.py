from collections.abc import Mapping
from types import MappingProxyType

from app.core.enums import LeadStatus

TERMINAL_CLOSED_STATUSES: frozenset[LeadStatus] = frozenset({LeadStatus.WON})
REOPENABLE_CLOSED_STATUSES: frozenset[LeadStatus] = frozenset(
    {LeadStatus.LOST, LeadStatus.DISQUALIFIED}
)
CLOSED_STATUSES: frozenset[LeadStatus] = (
    TERMINAL_CLOSED_STATUSES | REOPENABLE_CLOSED_STATUSES
)
CLOSE_REASON_REQUIRED_STATUSES: frozenset[LeadStatus] = frozenset(
    {LeadStatus.LOST, LeadStatus.DISQUALIFIED}
)

LEAD_STATUS_TRANSITIONS: Mapping[LeadStatus, frozenset[LeadStatus]] = MappingProxyType(
    {
        LeadStatus.NEW: frozenset(
            {
                LeadStatus.RESEARCHING,
                LeadStatus.QUALIFIED,
                LeadStatus.OUTREACH_PENDING_APPROVAL,
                LeadStatus.CONTACTED,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.RESEARCHING: frozenset(
            {
                LeadStatus.QUALIFIED,
                LeadStatus.OUTREACH_PENDING_APPROVAL,
                LeadStatus.CONTACTED,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.QUALIFIED: frozenset(
            {
                LeadStatus.OUTREACH_PENDING_APPROVAL,
                LeadStatus.CONTACTED,
                LeadStatus.MEETING_SCHEDULED,
                LeadStatus.PROPOSAL_SENT,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.OUTREACH_PENDING_APPROVAL: frozenset(
            {
                LeadStatus.QUALIFIED,
                LeadStatus.CONTACTED,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.CONTACTED: frozenset(
            {
                LeadStatus.REPLIED,
                LeadStatus.INTERESTED,
                LeadStatus.MEETING_SCHEDULED,
                LeadStatus.PROPOSAL_SENT,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.REPLIED: frozenset(
            {
                LeadStatus.INTERESTED,
                LeadStatus.MEETING_SCHEDULED,
                LeadStatus.PROPOSAL_SENT,
                LeadStatus.CONTACTED,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.INTERESTED: frozenset(
            {
                LeadStatus.MEETING_SCHEDULED,
                LeadStatus.PROPOSAL_SENT,
                LeadStatus.WON,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.MEETING_SCHEDULED: frozenset(
            {
                LeadStatus.INTERESTED,
                LeadStatus.PROPOSAL_SENT,
                LeadStatus.WON,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.PROPOSAL_SENT: frozenset(
            {
                LeadStatus.MEETING_SCHEDULED,
                LeadStatus.WON,
                LeadStatus.LOST,
                LeadStatus.DISQUALIFIED,
            }
        ),
        LeadStatus.WON: frozenset(),
        LeadStatus.LOST: frozenset(
            {
                LeadStatus.RESEARCHING,
                LeadStatus.QUALIFIED,
            }
        ),
        LeadStatus.DISQUALIFIED: frozenset(
            {
                LeadStatus.RESEARCHING,
                LeadStatus.QUALIFIED,
            }
        ),
    }
)


def is_transition_allowed(current_status: LeadStatus, target_status: LeadStatus) -> bool:
    """Return True when transitioning from current_status to target_status is permitted."""
    return target_status in LEAD_STATUS_TRANSITIONS[LeadStatus(current_status)]
