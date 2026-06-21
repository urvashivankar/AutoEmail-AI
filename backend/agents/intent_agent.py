from agents.classification_rules import INTENTS, rule_based_intent
from agents.gemini_client import extract_json, get_gemini_model


def _normalize_confidence(value) -> int:
    try:
        score = float(value)
        if score <= 1:
            score *= 100
        return max(0, min(100, round(score)))
    except (TypeError, ValueError):
        return 70


def classify_intent(subject: str, body: str) -> dict:
    """
    Classify an email into a business intent.

    Returns:
        {
            "category": one of INTENTS,
            "confidence": integer percentage from 0 to 100,
            "reasoning": short explanation
        }
    """
    fallback = rule_based_intent(subject, body)
    model = get_gemini_model()
    if not model:
        return fallback

    prompt = f"""
You are an email intelligence classifier.

Classify the email into exactly one of these intents:
{", ".join(INTENTS)}

Return only valid JSON with:
- category: one of the allowed intents
- confidence: integer from 0 to 100
- reasoning: one concise sentence explaining the evidence from the email

Subject:
{subject or ""}

Body:
{body or ""}
"""

    try:
        response = model.generate_content(prompt)
        data = extract_json(response.text)
        category = data.get("category")
        if category not in INTENTS:
            return fallback

        reasoning = str(data.get("reasoning") or fallback["reasoning"]).strip()
        return {
            "category": category,
            "confidence": _normalize_confidence(data.get("confidence")),
            "reasoning": reasoning,
        }
    except Exception as exc:
        print(f"Intent Agent Gemini error: {exc}")
        return fallback
