import smtplib
import imaplib
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import make_msgid
import os
from dotenv import load_dotenv

load_dotenv()
EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_APP_PASSWORD = (os.getenv("EMAIL_APP_PASSWORD") or "").replace(" ", "")

# The Email Sender Agent's job is to dispatch the approved reply via SMTP

def normalize_email_address(address: str) -> str:
    if "<" in address and ">" in address:
        return address.split("<")[1].split(">")[0].strip()
    return address.strip()

def send_email(to_address: str, subject: str, reply_content: str) -> dict:
    """
    Sends an email using Gmail's SMTP server.
    """
    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        print("Missing email credentials. Cannot send email.")
        return {"success": False, "error": "Missing Gmail credentials", "message_id": None}
        
    try:
        msg = MIMEMultipart()
        msg['From'] = EMAIL_ADDRESS
        msg['To'] = normalize_email_address(to_address)
        msg['Subject'] = f"Re: {subject}"
        msg['Message-ID'] = make_msgid(domain="autoemail-ai.local")
        
        msg.attach(MIMEText(reply_content, 'plain'))
        
        with smtplib.SMTP('smtp.gmail.com', 587, timeout=20) as server:
            server.starttls()
            server.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
            server.send_message(msg)
        return {"success": True, "error": None, "message_id": msg['Message-ID']}
    except Exception as e:
        print(f"Error sending email: {e}")
        return {"success": False, "error": str(e), "message_id": None}

def verify_sent_mail(to_address: str, subject: str, message_id: str = None) -> bool:
    """
    Confirms the reply exists in Gmail Sent Mail through IMAP.
    """
    if not EMAIL_ADDRESS or not EMAIL_APP_PASSWORD:
        return False

    recipient = normalize_email_address(to_address)
    reply_subject = f"Re: {subject}"
    sent_folders = ['"[Gmail]/Sent Mail"', '"[Google Mail]/Sent Mail"', '"Sent Mail"', '"Sent"']

    try:
        time.sleep(1)
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(EMAIL_ADDRESS, EMAIL_APP_PASSWORD)
        for folder in sent_folders:
            status, _ = mail.select(folder, readonly=True)
            if status != "OK":
                continue

            if message_id:
                status, data = mail.search(None, "HEADER", "Message-ID", message_id)
                if status == "OK" and data and data[0]:
                    mail.logout()
                    return True

            status, data = mail.search(None, "TO", recipient, "SUBJECT", reply_subject)
            if status == "OK" and data and data[0]:
                mail.logout()
                return True

        mail.logout()
    except Exception as e:
        print(f"Error verifying sent mail: {e}")

    return False
