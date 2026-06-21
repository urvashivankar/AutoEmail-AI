from database import EmailModel, SessionLocal
from agents.intent_agent import classify_intent
from agents.priority_agent import classify_priority
from agents.reply_agent import generate_reply
from agents.sentiment_agent import analyze_sentiment


def main():
    db = SessionLocal()
    try:
        emails = db.query(EmailModel).order_by(EmailModel.id.asc()).all()
        for email in emails:
            intent_data = classify_intent(email.subject, email.content)
            intent = intent_data.get("category")
            confidence = intent_data.get("confidence")
            reasoning = intent_data.get("reasoning")

            priority_data = classify_priority(email.subject, email.content, intent)
            priority = priority_data.get("category")

            sentiment_data = analyze_sentiment(email.subject, email.content)
            sentiment = (
                sentiment_data[0]
                if isinstance(sentiment_data, tuple)
                else sentiment_data.get("category", "Neutral")
            )

            email.intent = intent
            email.priority = priority
            email.sentiment = sentiment
            email.ai_confidence = confidence
            email.ai_reasoning = reasoning
            email.suggested_reply = generate_reply(email.subject, email.content, intent, priority)

        db.commit()
        print(f"Reclassified {len(emails)} emails.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
