from sqlalchemy.orm import Session
from database import EmailModel

# The Approval Agent's job is to update the final processed email state
# and mark it as 'Pending' for human review.

def request_human_approval(db: Session, email_id: int, intent: str, priority: str, 
                           sentiment: str, suggested_reply: str, 
                           ai_confidence: float = None, ai_reasoning: str = None):
    """
    Updates the email record in the DB with the AI generated data
    and sets its status to 'Pending' approval.
    """
    email = db.query(EmailModel).filter(EmailModel.id == email_id).first()
    
    if email:
        email.intent = intent
        email.priority = priority
        email.sentiment = sentiment
        email.suggested_reply = suggested_reply
        email.ai_confidence = ai_confidence
        email.ai_reasoning = ai_reasoning
        email.status = "pending"
        email.approval_status = "pending"
        email.delivery_status = "not_sent"
        email.sent_verified = False
        db.commit()
        db.refresh(email)
        return email
    return None
