from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import Session
import datetime
from database import ActivityLog

def log_activity(db: Session, agent_name: str, action: str, email_id: int = None):
    """Record an activity in the ActivityLog table.
    Args:
        db: Database session.
        agent_name: Name of the agent performing the action.
        action: Human‑readable description of what happened.
        email_id: Optional email ID the action relates to.
    """
    entry = ActivityLog(
        timestamp=datetime.datetime.utcnow(),
        agent_name=agent_name,
        action=action,
        email_id=email_id,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
