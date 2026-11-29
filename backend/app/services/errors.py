"""Errors that services raise. main.py turns them into HTTP responses,
so routes stay small and services do not need to know about HTTP."""


class NotFoundError(Exception):
    """Something does not exist (404)."""


class ConflictError(Exception):
    """The request clashes with existing data, like a used email (409)."""


class InvalidInputError(Exception):
    """The input is not valid (400)."""


class AuthError(Exception):
    """Wrong password, missing token or expired token (401)."""


class LimitReachedError(Exception):
    """A usage limit is used up, like the daily AI questions (429)."""
