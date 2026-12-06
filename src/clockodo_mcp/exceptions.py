"""
Exceptions whose message is written for the MCP client.

Tools report these to the caller as they are (see errors.py). They subclass
the built-in types they replace, so existing ``except ValueError`` and
``except PermissionError`` handlers keep working, but a library's own
ValueError (e.g. a JSON decode error) or an OS PermissionError is never
mistaken for one.
"""


class UserInputError(ValueError):
    """The caller's arguments cannot be used (bad range, nothing to change...)."""


class AccessDeniedError(PermissionError):
    """The caller may not act on this object (not their entry, own absence...)."""


class ConfigError(ValueError):
    """A setting read at call time is invalid (e.g. CLOCKODO_TIMEZONE)."""
