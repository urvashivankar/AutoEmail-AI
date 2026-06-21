import imaplib
import email
from email.header import decode_header
import os
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from database import EmailModel

load_dotenv()
EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_APP_PASSWORD = (os.getenv("EMAIL_APP_PASSWORD") or "").replace(" ", "")

# The Email Reader Agent's job is to read real emails from Gmail via IMAP
# and insert them into the database so they can be processed by the pipeline.

def decode_mime_words(s):
    if not s:
        return ""
    decoded = decode_header(s)
    res = ""
    for b, enc in decoded:
        if isinstance(b, bytes):
            res += b.decode(enc or 'utf-8', errors='ignore')
        else:
            res += str(b)
    return res

def read_emails_from_source(db: Session, max_emails: int = 5):
    """
    Reads the latest inbox emails from Gmail using IMAP and stores only new messages.
    """
    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        print("Missing email credentials in .env")
        return 0
        
    added_count = 0
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
        mail.select("inbox")
        
        # Search recent inbox messages. Gmail often marks mail as read before this app sees it,
        # so relying only on UNSEEN makes the pipeline look like it completed without work.
        status, messages = mail.search(None, "ALL")
        if status != "OK" or not messages[0]:
            return 0
            
        email_ids = messages[0].split()
        
        # Take up to max_emails to avoid spamming
        for e_id in email_ids[-max_emails:]:
            res, msg_data = mail.fetch(e_id, "(RFC822)")
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    subject = decode_mime_words(msg.get("Subject"))
                    sender = decode_mime_words(msg.get("From"))
                    message_id = msg.get("Message-ID")
                    
                    if not message_id:
                        message_id = f"imap_{e_id.decode()}" # fallback
                        
                    # Extract plain text content
                    content = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_type() == "text/plain":
                                payload = part.get_payload(decode=True)
                                if payload:
                                    content += payload.decode(errors='ignore')
                    else:
                        payload = msg.get_payload(decode=True)
                        if payload:
                            content = payload.decode(errors='ignore')
                            
                    # Check if already in DB
                    existing = db.query(EmailModel).filter(EmailModel.original_id == message_id).first()
                    if not existing:
                        new_email = EmailModel(
                            original_id=message_id,
                            subject=subject or "No Subject",
                            sender=sender or "Unknown",
                            content=content.strip()[:1000], # Truncate very long emails
                            status="Unprocessed"
                        )
                        db.add(new_email)
                        added_count += 1
                        
        db.commit()
        mail.close()
        mail.logout()
    except Exception as e:
        print(f"IMAP Error: {e}")
        
    return added_count
