from sqlalchemy import create_engine, Column, Integer, String, Text, Float, DateTime, Boolean, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
import datetime

# SQLite Database URL
SQLALCHEMY_DATABASE_URL = "sqlite:///./database_v4.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class EmailModel(Base):
    __tablename__ = "emails"

    id = Column(Integer, primary_key=True, index=True)
    original_id = Column(String, unique=True, index=True) # ID from IMAP
    subject = Column(String, index=True)
    sender = Column(String, index=True)
    content = Column(Text)
    
    # AI Analysis Fields
    intent = Column(String, nullable=True)
    priority = Column(String, nullable=True)
    sentiment = Column(String, nullable=True)
    suggested_reply = Column(Text, nullable=True)
    
    # AI Transparency Fields
    ai_confidence = Column(Float, nullable=True)
    ai_reasoning = Column(Text, nullable=True)
    
    # Agent Workflow Status
    status = Column(String, default="Unprocessed") # Unprocessed, pending, replied, rejected, send_failed
    approval_status = Column(String, default="none") # none, pending, approved, rejected
    replied_at = Column(DateTime, nullable=True)
    delivery_status = Column(String, default="not_sent") # not_sent, sent, failed, unverified
    sent_verified = Column(Boolean, default=False)
    sent_verified_at = Column(DateTime, nullable=True)

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    agent_name = Column(String, index=True)
    action = Column(String)
    email_id = Column(Integer, nullable=True)

class ReplyHistory(Base):
    __tablename__ = "reply_history"

    id = Column(Integer, primary_key=True, index=True)
    email_id = Column(Integer, index=True)
    original_subject = Column(String)
    generated_reply = Column(Text)
    sent_at = Column(DateTime, default=datetime.datetime.utcnow)
    status = Column(String, default="sent")

Base.metadata.create_all(bind=engine)

def migrate_schema():
    """Add new workflow columns when an existing SQLite DB is reused."""
    inspector = inspect(engine)
    email_columns = {col["name"] for col in inspector.get_columns("emails")}
    migrations = {
        "approval_status": "ALTER TABLE emails ADD COLUMN approval_status VARCHAR DEFAULT 'none'",
        "replied_at": "ALTER TABLE emails ADD COLUMN replied_at DATETIME",
        "delivery_status": "ALTER TABLE emails ADD COLUMN delivery_status VARCHAR DEFAULT 'not_sent'",
        "sent_verified": "ALTER TABLE emails ADD COLUMN sent_verified BOOLEAN DEFAULT 0",
        "sent_verified_at": "ALTER TABLE emails ADD COLUMN sent_verified_at DATETIME",
    }
    with engine.begin() as conn:
        for column, statement in migrations.items():
            if column not in email_columns:
                conn.execute(text(statement))
        conn.execute(text("""
            UPDATE emails
            SET status = 'send_failed',
                approval_status = 'approved',
                delivery_status = 'failed',
                sent_verified = 0
            WHERE status = 'Approved'
              AND COALESCE(delivery_status, 'not_sent') NOT IN ('sent', 'verified')
        """))
        conn.execute(text("""
            UPDATE emails
            SET status = 'rejected',
                approval_status = 'rejected',
                delivery_status = 'not_sent'
            WHERE status = 'Rejected'
        """))

migrate_schema()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
