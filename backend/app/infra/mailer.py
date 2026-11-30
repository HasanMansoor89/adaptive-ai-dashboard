import smtplib
from email.message import EmailMessage
from typing import Protocol


class PasswordResetMailer(Protocol):
    """Interface for sending transactional password-reset emails."""

    def send_password_reset(self, *, to_email: str, reset_url: str, ttl_minutes: int) -> None: ...


class SmtpPasswordResetMailer:
    """SMTP mailer for password-reset verification links."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str,
        password: str,
        from_email: str,
        use_tls: bool = True,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_email = from_email
        self.use_tls = use_tls

    def send_password_reset(self, *, to_email: str, reset_url: str, ttl_minutes: int) -> None:
        msg = EmailMessage()
        msg["Subject"] = "Reset your Adaptive AI Dashboard password"
        msg["From"] = self.from_email
        msg["To"] = to_email
        msg.set_content(
            "You requested a password reset for your Adaptive AI Dashboard account.\n\n"
            f"Open this single-use link within {ttl_minutes} minutes:\n{reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        )

        with smtplib.SMTP(self.host, self.port, timeout=15) as server:
            if self.use_tls:
                server.starttls()
            if self.username and self.password:
                server.login(self.username, self.password)
            server.send_message(msg)
