"""AUTH password + per-client ACL."""

import hmac
import os


class AuthManager:
    """Optional password protection via PYROCACHE_PASSWORD env var."""

    def __init__(self) -> None:
        self.password: str | None = os.environ.get("PYROCACHE_PASSWORD")

    @property
    def required(self) -> bool:
        """True if a password is configured."""
        return self.password is not None

    def verify(self, password: str) -> bool:
        """Constant-time password comparison."""
        if self.password is None:
            return True
        return hmac.compare_digest(password.encode(), self.password.encode())
