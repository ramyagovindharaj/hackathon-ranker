import smtplib, ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

SENDER_EMAIL = "ramya1801g@gmail.com"
APP_PASSWORD = "dbpsttnzvupjbiru"

to = "ramya1801g@gmail.com"  # put your valid email here

msg = MIMEMultipart()
msg["Subject"] = "SMTP Test"
msg["From"] = SENDER_EMAIL
msg["To"] = to
msg.attach(MIMEText("This is a test email."))

try:
    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(SENDER_EMAIL, APP_PASSWORD)
        server.send_message(msg)
    print("SUCCESS: Email sent!")
except Exception as e:
    print("ERROR:", repr(e))
