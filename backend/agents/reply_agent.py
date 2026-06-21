from agents.classification_rules import fallback_reply
from agents.gemini_client import get_gemini_model


def generate_reply(subject: str, content: str, intent: str, priority: str | None = None) -> str:
    """
    Generate a personalized reply using Gemini when configured.

    The fallback is still intent-aware and content-aware; it does not use the old
    generic "looking into this" default.
    """
    model = get_gemini_model()
    if not model:
        return fallback_reply(subject, content, intent, priority)

    prompt = f"""
You are a professional email response assistant.

Write a personalized reply for this email.
Rules:
- Use the detected intent: {intent}
- Priority: {priority or "Not specified"}
- Keep it polite, specific, and under 3 sentences
- Refer to the subject or email content naturally
- Do not invent facts, dates, approvals, or ticket numbers
- Do not use a generic default response

Subject:
{subject or ""}

Body:
{content or ""}
"""

    try:
        response = model.generate_content(prompt)
        reply = (response.text or "").strip()
        if reply:
            return reply
    except Exception as exc:
        print(f"Reply Agent Gemini error: {exc}")

    return fallback_reply(subject, content, intent, priority)
