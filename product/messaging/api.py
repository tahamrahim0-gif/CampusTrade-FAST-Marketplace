"""Public API facade for the messaging module (Rule X-1 / D-2)."""

from messaging.services import MAX_MESSAGE_CHARS, MessageDTO, MessagingService, ThreadDTO

__all__ = ["MAX_MESSAGE_CHARS", "MessageDTO", "MessagingService", "ThreadDTO"]
