from agents.classification_rules import rule_based_priority


def classify_priority(subject: str, body: str, intent: str | None = None) -> dict:
    """
    Apply explicit business priority rules.

    HIGH:
    - Complaint
    - Security Alert
    - Urgent keywords
    - Payment issues

    MEDIUM:
    - Leave Request
    - Meeting Request
    - Support Request

    LOW:
    - Personal
    - General Inquiry
    """
    return rule_based_priority(subject, body, intent)
