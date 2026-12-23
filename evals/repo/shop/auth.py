"""Passwords and login throttling."""


def password_problems(password: str) -> list[str]:
    """List the rules a password breaks. An empty list means it is acceptable."""
    problems = []
    if len(password) < 8:
        problems.append("too short")
    if not any(c.isdigit() for c in password):
        problems.append("needs a digit")
    if not any(c.isupper() for c in password):
        problems.append("needs an uppercase letter")
    return problems


class LoginThrottle:
    """Locks an account after too many failed logins in a row."""

    def __init__(self, limit: int = 3) -> None:
        self.limit = limit
        self.failures: dict[str, int] = {}

    def record(self, user: str, success: bool) -> None:
        self.failures[user] = 0 if success else self.failures.get(user, 0) + 1

    def is_locked(self, user: str) -> bool:
        return self.failures.get(user, 0) >= self.limit
