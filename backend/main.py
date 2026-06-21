from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import or_
from pydantic import BaseModel
import os
import imaplib
import smtplib
import datetime
from dotenv import load_dotenv

from database import engine, Base, get_db, EmailModel, ActivityLog, ReplyHistory
from agents.email_reader import read_emails_from_source
from agents.intent_agent import classify_intent
from agents.priority_agent import classify_priority
from agents.sentiment_agent import analyze_sentiment
from agents.reply_agent import generate_reply
from agents.approval_agent import request_human_approval
from agents.email_sender import send_email, verify_sent_mail

load_dotenv()

app = FastAPI(title="AutoEmail AI - Enterprise Agent Platform")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)

class ActionRequest(BaseModel):
    action: str

def log_activity(db: Session, agent_name: str, action: str, email_id: int = None):
    """Helper to write a timestamped log entry."""
    entry = ActivityLog(agent_name=agent_name, action=action, email_id=email_id)
    db.add(entry)
    db.commit()

@app.get("/")
def read_root():
    return {"message": "Email Agent API is running!"}

@app.get("/api/stats")
def get_stats(db: Session = Depends(get_db)):
    total = db.query(EmailModel).count()
    unread = db.query(EmailModel).filter(EmailModel.status == "Unprocessed").count()
    pending = db.query(EmailModel).filter(
        EmailModel.status.in_(["Pending", "pending"]),
        or_(
            EmailModel.approval_status == "pending",
            EmailModel.approval_status == "none",
            EmailModel.approval_status.is_(None),
        )
    ).count()
    auto_replied = db.query(EmailModel).filter(
        EmailModel.status.in_(["replied", "sent", "Approved"]),
        EmailModel.delivery_status.in_(["sent", "verified", None])
    ).count()
    total_processed = db.query(EmailModel).filter(EmailModel.status != "Unprocessed").count()
    high_priority = db.query(EmailModel).filter(EmailModel.priority == "High").count()
    positive = db.query(EmailModel).filter(EmailModel.sentiment == "Positive").count()
    neutral = db.query(EmailModel).filter(EmailModel.sentiment == "Neutral").count()
    negative = db.query(EmailModel).filter(EmailModel.sentiment == "Negative").count()

    intents = db.query(EmailModel.intent).all()
    intent_counts = {}
    for i in intents:
        name = i[0] or "Unknown"
        intent_counts[name] = intent_counts.get(name, 0) + 1

    return {
        "total": total, "total_processed": total_processed, "unread": unread, "pending": pending,
        "auto_replied": auto_replied, "high_priority": high_priority,
        "sentiments": {"Positive": positive, "Neutral": neutral, "Negative": negative},
        "intent_breakdown": intent_counts
    }

@app.get("/api/emails")
def get_emails(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    skip = (page - 1) * limit
    total = db.query(EmailModel).count()
    emails = db.query(EmailModel).order_by(EmailModel.id.desc()).offset(skip).limit(limit).all()
    total_pages = (total + limit - 1) // limit
    return {"emails": emails, "page": page, "limit": limit, "total": total, "total_pages": total_pages}

@app.get("/api/emails/queue")
def get_approval_queue(db: Session = Depends(get_db)):
    """Returns all emails that are Pending human approval."""
    emails = db.query(EmailModel).filter(
        EmailModel.status.in_(["Pending", "pending"]),
        or_(
            EmailModel.approval_status == "pending",
            EmailModel.approval_status == "none",
            EmailModel.approval_status.is_(None),
        )
    ).order_by(EmailModel.id.desc()).all()
    return {"emails": emails, "total": len(emails)}

@app.get("/api/emails/{email_id}")
def get_email_details(email_id: int, db: Session = Depends(get_db)):
    email = db.query(EmailModel).filter(EmailModel.id == email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")
    return email

@app.put("/api/emails/{email_id}/status")
def update_email_status(email_id: int, request: ActionRequest, db: Session = Depends(get_db)):
    email = db.query(EmailModel).filter(EmailModel.id == email_id).first()
    if not email:
        raise HTTPException(status_code=404, detail="Email not found")

    delivery_status = email.delivery_status or "not_sent"
    action = request.action.lower()
    now = datetime.datetime.utcnow()

    if action in ["approve", "retry"]:
        if not email.suggested_reply:
            raise HTTPException(status_code=400, detail="No generated reply is available for this email")

        delivery = send_email(email.sender, email.subject, email.suggested_reply)
        email.approval_status = "approved"
        email.replied_at = now

        if delivery["success"]:
            sent_verified = verify_sent_mail(email.sender, email.subject, delivery.get("message_id"))
            email.status = "replied"
            email.delivery_status = "sent"
            email.sent_verified = bool(sent_verified)
            email.sent_verified_at = datetime.datetime.utcnow() if sent_verified else None
            delivery_status = "sent"
            db.add(ReplyHistory(
                email_id=email.id,
                original_subject=email.subject,
                generated_reply=email.suggested_reply,
                sent_at=email.replied_at,
                status="sent",
            ))
            log_activity(db, "Approval Agent", f"Approved reply for '{email.subject}'", email.id)
            if sent_verified:
                log_activity(db, "Sender Agent", f"Sent reply to {email.sender} and verified in Gmail Sent Mail", email.id)
            else:
                log_activity(db, "Sender Agent", f"Sent reply to {email.sender}; Gmail Sent Mail verification pending", email.id)
        else:
            email.status = "send_failed"
            email.delivery_status = "failed"
            email.sent_verified = False
            delivery_status = "failed"
            log_activity(db, "Approval Agent", f"Approved reply for '{email.subject}'", email.id)
            log_activity(db, "Sender Agent", f"Failed to send reply to {email.sender}: {delivery.get('error')}", email.id)
    elif action == "reject":
        email.status = "rejected"
        email.approval_status = "rejected"
        email.delivery_status = "not_sent"
        log_activity(db, "Approval Agent", f"Rejected '{email.subject}'", email.id)
    else:
        raise HTTPException(status_code=400, detail="Invalid action")

    db.commit()
    db.refresh(email)
    return {
        "status": "Success",
        "email_id": email.id,
        "new_status": email.status,
        "delivery_status": delivery_status,
        "delivery_error": delivery.get("error") if action in ["approve", "retry"] else None,
        "approval_status": email.approval_status,
        "replied_at": email.replied_at.isoformat() if email.replied_at else None,
        "sent_verified": bool(email.sent_verified),
    }

@app.get("/api/activity")
def get_activity(db: Session = Depends(get_db)):
    logs = db.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(7).all()
    return [
        {
            "timestamp": log.timestamp.isoformat(),
            "agent": log.agent_name,
            "action": log.action,
            "email_id": log.email_id,
        }
        for log in logs
    ]

@app.get("/api/health")
def get_health():
    # Simple health check for each agent (placeholder values)
    return {
        "EmailReader": "online",
        "IntentAgent": "online",
        "PriorityAgent": "online",
        "SentimentAgent": "online",
        "ReplyAgent": "online",
        "ApprovalAgent": "online",
        "SenderAgent": "online",
    }

@app.get("/api/gmail_status")
def gmail_status():
    # Check if env variables are present – basic status indicator
    from os import getenv
    email = getenv("EMAIL_ADDRESS")
    pwd = getenv("EMAIL_APP_PASSWORD")
    if email and pwd:
        return {"connected": True, "address": email}
    return {"connected": False, "address": None}

@app.post("/api/process")
def process_emails(db: Session = Depends(get_db)):
    """
    Triggers the Agent Workflow Pipeline.
    """
    try:
        # 1. Email Reader Agent: Fetch from source into DB
        read_emails_from_source(db)
        
        # Get all unprocessed emails
        unprocessed_emails = db.query(EmailModel).filter(EmailModel.status == "Unprocessed").all()
        processed_count = 0
        
        processed_emails_data = []
        for email in unprocessed_emails:
            # 2. Intent Agent
            intent_data = classify_intent(email.subject, email.content)
            intent = intent_data.get("category")
            confidence = intent_data.get("confidence")
            reasoning = intent_data.get("reasoning")
            
            # 3. Priority Agent
            priority_data = classify_priority(email.subject, email.content, intent)
            priority = priority_data.get("category")
            
            # 4. Sentiment Agent
            sentiment_data = analyze_sentiment(email.subject, email.content)
            sentiment = sentiment_data[0] if isinstance(sentiment_data, tuple) else sentiment_data.get("category", "Neutral")
            
            # 5. Reply Agent
            suggested_reply = generate_reply(email.subject, email.content, intent, priority)
            
            # 6. Approval Agent (now also stores confidence and reasoning)
            request_human_approval(db, email.id, intent, priority, sentiment, suggested_reply, confidence, reasoning)
            
            # Log activity for each step
            from datetime import datetime
            for step_name, detail in [
                ("Intent", f"Classified as {intent} (confidence {float(confidence or 0):.2f})"),
                ("Priority", f"Set priority {priority}"),
                ("Sentiment", f"Sentiment {sentiment}"),
                ("Reply", "Generated draft reply"),
                ("Approval", "Queued for human approval")
            ]:
                from agents.activity_log import log_activity
                log_activity(db, step_name, detail, email.id)
            
            processed_emails_data.append({
                "subject": email.subject,
                "sender": email.sender,
                "intent": intent,
                "priority": priority,
                "suggested_reply": suggested_reply
            })
            processed_count += 1
        
        return {
            "message": f"Pipeline completed. Processed {processed_count} emails.",
            "processed_emails": processed_emails_data
        }
    except Exception as e:
        import traceback
        error_msg = traceback.format_exc()
        print(f"Error processing emails: {error_msg}")
        with open("error.log", "w") as f:
            f.write(error_msg)
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=str(e))

from fastapi.responses import StreamingResponse
import json
import asyncio

try:
    from agents.workflow_graph import email_graph
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    print("⚠️  langgraph not installed. Run: pip install langgraph langchain-groq")

@app.get("/api/process-stream")
async def process_stream(db: Session = Depends(get_db)):
    """
    Real-time streaming pipeline using LangGraph and Server-Sent Events.
    """
    def generate():
        try:
            # 1. Fetch from Gmail
            read_emails_from_source(db)
            unprocessed = db.query(EmailModel).filter(EmailModel.status == "Unprocessed").all()
            
            if not unprocessed:
                yield f"data: {json.dumps({'event': 'no_emails', 'message': 'No new inbox emails found'})}\n\n"
                return
                
            for email in unprocessed:
                yield f"data: {json.dumps({'event': 'start_email', 'email': {'subject': email.subject, 'sender': email.sender}})}\n\n"
                
                initial_state = {
                    "email_id": email.id,
                    "subject": email.subject,
                    "content": email.content,
                    "sender": email.sender
                }
                
                final_state = dict(initial_state)
                
                if LANGGRAPH_AVAILABLE:
                    # Stream the LangGraph execution node by node
                    for step in email_graph.stream(initial_state):
                        for node_name, state_update in step.items():
                            final_state.update(state_update)
                            yield f"data: {json.dumps({'event': 'node_complete', 'node': node_name, 'update': state_update})}\n\n"
                else:
                    # Fallback: run agents sequentially and emit events manually
                    intent_data = classify_intent(email.subject, email.content)
                    intent = intent_data.get("category"); confidence = intent_data.get("confidence"); reasoning = intent_data.get("reasoning")
                    final_state.update({"intent": intent, "confidence": confidence, "reasoning": reasoning})
                    yield f"data: {json.dumps({'event': 'node_complete', 'node': 'intent_agent', 'update': {'intent': intent}})}\n\n"
                    
                    priority_data = classify_priority(email.subject, email.content, intent)
                    priority = priority_data.get("category")
                    final_state.update({"priority": priority})
                    yield f"data: {json.dumps({'event': 'node_complete', 'node': 'priority_agent', 'update': {'priority': priority}})}\n\n"
                    
                    sentiment_data = analyze_sentiment(email.subject, email.content)
                    sentiment = sentiment_data[0] if isinstance(sentiment_data, tuple) else sentiment_data.get("category", "Neutral")
                    final_state.update({"sentiment": sentiment})
                    yield f"data: {json.dumps({'event': 'node_complete', 'node': 'sentiment_agent', 'update': {'sentiment': sentiment}})}\n\n"
                    
                    reply = generate_reply(email.subject, email.content, intent, priority)
                    final_state.update({"suggested_reply": reply})
                    yield f"data: {json.dumps({'event': 'node_complete', 'node': 'reply_agent', 'update': {'suggested_reply': reply}})}\n\n"
                
                # Approval Routing
                request_human_approval(
                    db, email.id, 
                    final_state.get("intent"), 
                    final_state.get("priority"), 
                    final_state.get("sentiment"), 
                    final_state.get("suggested_reply"), 
                    final_state.get("confidence"), 
                    final_state.get("reasoning")
                )
                yield f"data: {json.dumps({'event': 'approval_complete', 'status': 'Pending Approval'})}\n\n"
                
            yield f"data: {json.dumps({'event': 'completed', 'message': f'Processed {len(unprocessed)} emails'})}\n\n"
        except Exception as e:
            import traceback
            print(traceback.format_exc())
            yield f"data: {json.dumps({'event': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")
