import re

INTENTS = [
    "Leave Request",
    "Complaint",
    "Support Request",
    "Job Application",
    "Invoice",
    "Meeting Request",
    "Security Alert",
    "Personal",
    "General Inquiry",
]

INTENT_KEYWORDS = {
    "Leave Request": [
        "leave",
        "sick leave",
        "vacation",
        "holiday",
        "day off",
        "time off",
        "pto",
        "absent",
        "hr",
    ],
    "Complaint": [
        "complaint",
        "unhappy",
        "disappointed",
        "bad experience",
        "poor service",
        "not satisfied",
        "issue has not been resolved",
        "escalate",
    ],
    "Support Request": [
        "support",
        "help",
        "bug",
        "error",
        "not working",
        "unable to",
        "can't login",
        "cannot login",
        "technical issue",
        "ticket",
    ],
    "Job Application": [
        "resume",
        "cv",
        "job application",
        "apply",
        "applying",
        "position",
        "role",
        "candidate",
        "recruitment",
        "hiring",
    ],
    "Invoice": [
        "invoice",
        "bill",
        "payment",
        "receipt",
        "purchase order",
        "po number",
        "amount due",
        "finance",
    ],
    "Meeting Request": [
        "meeting",
        "schedule",
        "calendar",
        "call",
        "appointment",
        "availability",
        "sync",
        "discuss",
    ],
    "Security Alert": [
        "security",
        "alert",
        "breach",
        "phishing",
        "suspicious",
        "unauthorized",
        "password reset",
        "mfa",
        "malware",
        "compromised",
    ],
    "Personal": [
        "love",
        "miss you",
        "hello",
        "hi ",
        "dear friend",
        "family",
        "birthday",
        "personal",
    ],
    "General Inquiry": [
        "question",
        "inquiry",
        "information",
        "details",
        "please let me know",
        "could you tell",
        "want to know",
    ],
}

URGENT_KEYWORDS = [
    "urgent",
    "asap",
    "immediately",
    "emergency",
    "critical",
    "high priority",
    "right away",
]

PAYMENT_ISSUE_KEYWORDS = [
    "payment failed",
    "payment issue",
    "refund",
    "chargeback",
    "overcharged",
    "billing issue",
    "transaction failed",
]


def normalize_text(subject: str, body: str) -> str:
    return f"{subject or ''}\n{body or ''}".lower()


def matched_keywords(text: str, keywords: list[str]) -> list[str]:
    matches = []
    for keyword in keywords:
        pattern = r"\b" + re.escape(keyword.lower()).replace(r"\ ", r"\s+") + r"\b"
        if re.search(pattern, text):
            matches.append(keyword)
    return matches


def rule_based_intent(subject: str, body: str) -> dict:
    text = normalize_text(subject, body)
    scored = []
    for intent, keywords in INTENT_KEYWORDS.items():
        matches = matched_keywords(text, keywords)
        if matches:
            scored.append((len(matches), intent, matches))

    if not scored:
        return {
            "category": "General Inquiry",
            "confidence": 62,
            "reasoning": "The email does not contain a strong specialized signal, so it is treated as a general inquiry.",
        }

    scored.sort(reverse=True)
    score, intent, matches = scored[0]
    confidence = min(98, 72 + score * 8)
    keyword_text = ", ".join(matches[:5])
    return {
        "category": intent,
        "confidence": confidence,
        "reasoning": f"The email matches {intent.lower()} because it contains keywords or phrases such as {keyword_text}.",
    }


def rule_based_priority(subject: str, body: str, intent: str | None = None) -> dict:
    text = normalize_text(subject, body)
    urgent_matches = matched_keywords(text, URGENT_KEYWORDS)
    payment_matches = matched_keywords(text, PAYMENT_ISSUE_KEYWORDS)

    if intent in {"Complaint", "Security Alert"}:
        return {
            "category": "High",
            "confidence": 95,
            "reasoning": f"{intent} emails require immediate attention.",
        }
    if urgent_matches:
        return {
            "category": "High",
            "confidence": 92,
            "reasoning": f"The email contains urgent language such as {', '.join(urgent_matches[:3])}.",
        }
    if payment_matches:
        return {
            "category": "High",
            "confidence": 92,
            "reasoning": f"The email mentions payment issues such as {', '.join(payment_matches[:3])}.",
        }
    if intent in {"Leave Request", "Meeting Request", "Support Request", "Job Application", "Invoice"}:
        return {
            "category": "Medium",
            "confidence": 86,
            "reasoning": f"{intent} emails should be handled in the normal business workflow.",
        }
    if intent in {"Personal", "General Inquiry"}:
        return {
            "category": "Low",
            "confidence": 84,
            "reasoning": f"{intent} emails are usually informational and not immediately urgent.",
        }
    return {
        "category": "Medium",
        "confidence": 70,
        "reasoning": "The email has no urgent, security, complaint, or payment-risk signal.",
    }


def fallback_reply(subject: str, body: str, intent: str, priority: str | None = None) -> str:
    topic = subject.strip() if subject else "your message"
    replies = {
        "Leave Request": f"Your leave request regarding '{topic}' has been received and forwarded to HR for review.",
        "Complaint": f"We apologize for the inconvenience described in '{topic}'. Our team is reviewing your concern and will follow up with the next steps.",
        "Support Request": f"Your support request about '{topic}' has been received. Our support team will investigate and respond with an update.",
        "Job Application": f"Thank you for applying regarding '{topic}'. Our recruitment team will review your profile and contact you if there is a suitable match.",
        "Invoice": f"The invoice related to '{topic}' has been received and sent to the finance team for processing.",
        "Meeting Request": f"Thank you for the meeting request about '{topic}'. We will check availability and confirm a suitable time shortly.",
        "Security Alert": f"Security alert received for '{topic}'. Immediate investigation has been initiated and the relevant team has been notified.",
        "Personal": f"Thank you for your personal message about '{topic}'. I appreciate you reaching out and will respond personally.",
        "General Inquiry": f"Thank you for your inquiry about '{topic}'. We will review your question and share the relevant information shortly.",
    }
    return replies.get(intent, replies["General Inquiry"])
