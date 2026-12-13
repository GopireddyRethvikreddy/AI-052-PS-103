"""Custom domain and validation exceptions for the marketplace engine."""


class MarketplaceError(Exception):
    """Base exception for all marketplace domain errors."""


class ValidationError(MarketplaceError):
    """Raised when input data violates domain constraints."""


class NotFoundError(MarketplaceError):
    """Raised when a referenced entity does not exist."""


class DuplicateEventError(MarketplaceError):
    """Raised when an event ID has already been processed."""


class InvalidStateTransitionError(MarketplaceError):
    """Raised when an operation is invalid for the current session/entity state."""
