"""Sends the emails the app needs.

For now nothing is really sent: the email is written to the server log, so the
link can be copied from the terminal. To send real emails later, change only
this module; the code that calls it stays the same.
"""
import logging

logger = logging.getLogger("forum.email")


def send_confirmation_email(email: str, link: str) -> None:
    """Deliver the link that confirms ``email``."""
    logger.warning("Confirmation email for %s: %s", email, link)
