import os
import json
from dotenv import load_dotenv
import requests

def analyze_sentiment(subject: str, content: str) -> tuple:
    """Returns (sentiment, confidence_score, reasoning)"""
    load_dotenv(override=True)
    API_KEY = os.getenv("GROQ_API_KEY")
    
    if not API_KEY or API_KEY.startswith("your_"):
        text = (subject + " " + content).lower()
        sentiment = "Neutral"
        if "terrible" in text or "angry" in text or "refund" in text or "issue" in text:
            sentiment = "Negative"
        elif "great" in text or "thanks" in text or "love" in text or "good" in text:
            sentiment = "Positive"
        return sentiment, 0.5, "Fallback keyword matching used."
        
    try:
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json"
        }
        data = {
            "model": "llama3-8b-8192",
            "messages": [
                {"role": "system", "content": "You are an AI classifier. You MUST output ONLY valid JSON in the exact format: {\"category\": \"string\", \"confidence\": 0.95, \"reasoning\": \"string\"}. Do not add any extra text or markdown formatting."},
                {"role": "user", "content": f"Classify the sentiment of this email into exactly ONE category: [Positive, Neutral, Negative]\n\nSubject: {subject}\nContent: {content}"}
            ]
        }
        resp = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=data)
        if resp.status_code == 200:
            content_str = resp.json()["choices"][0]["message"]["content"].strip()
            if content_str.startswith("```json"):
                content_str = content_str.replace("```json", "").replace("```", "").strip()
            elif content_str.startswith("```"):
                content_str = content_str.replace("```", "").strip()
            
            try:
                parsed = json.loads(content_str)
                sentiment = parsed.get("category", "Neutral")
                conf = float(parsed.get("confidence", 0.0))
                reason = parsed.get("reasoning", "No reasoning provided.")
                return sentiment, conf, reason
            except json.JSONDecodeError:
                return "Neutral", 0.0, f"JSON parsing failed. Raw: {content_str}"
        else:
            print(f"Groq API Error: {resp.status_code} - {resp.text}")
            return "Neutral", 0.0, f"API Error: {resp.status_code}"
    except Exception as e:
        print(f"Error in Sentiment Agent: {e}")
        return "Neutral", 0.0, str(e)
