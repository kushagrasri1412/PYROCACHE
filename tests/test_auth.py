"""Tests for pyrocache.auth."""

import os

from pyrocache.auth import AuthManager
from pyrocache.commands import dispatch
from pyrocache.store import Store


class TestAuth:
    def setup_method(self):
        self.store = Store()

    def test_auth_required_noauth_error(self):
        """With password set, command before AUTH → NOAUTH error."""
        os.environ["PYROCACHE_PASSWORD"] = "secret"
        try:
            auth = AuthManager()
            state = {"authenticated": False}
            result = dispatch(self.store, ["GET", "foo"],
                              client_state=state, auth_manager=auth)
            assert b"NOAUTH" in result
        finally:
            del os.environ["PYROCACHE_PASSWORD"]

    def test_wrong_password(self):
        """AUTH with wrong password → WRONGPASS error."""
        os.environ["PYROCACHE_PASSWORD"] = "secret"
        try:
            auth = AuthManager()
            state = {"authenticated": False}
            result = dispatch(self.store, ["AUTH", "wrong"],
                              client_state=state, auth_manager=auth)
            assert b"WRONGPASS" in result
            assert not state["authenticated"]
        finally:
            del os.environ["PYROCACHE_PASSWORD"]

    def test_correct_password(self):
        """AUTH with correct password → OK, subsequent commands work."""
        os.environ["PYROCACHE_PASSWORD"] = "secret"
        try:
            auth = AuthManager()
            state = {"authenticated": False}
            result = dispatch(self.store, ["AUTH", "secret"],
                              client_state=state, auth_manager=auth)
            assert result == b"+OK\r\n"
            assert state["authenticated"]
            # Now commands should work
            dispatch(self.store, ["SET", "foo", "bar"], client_state=state, auth_manager=auth)
            result = dispatch(self.store, ["GET", "foo"], client_state=state, auth_manager=auth)
            assert result == b"$3\r\nbar\r\n"
        finally:
            del os.environ["PYROCACHE_PASSWORD"]

    def test_no_password_auth_ok(self):
        """Without password set, AUTH → OK regardless of argument."""
        # Ensure no password is set
        os.environ.pop("PYROCACHE_PASSWORD", None)
        auth = AuthManager()
        state = {"authenticated": True}
        result = dispatch(self.store, ["AUTH", "anything"],
                          client_state=state, auth_manager=auth)
        assert result == b"+OK\r\n"

    def test_auth_no_args(self):
        os.environ["PYROCACHE_PASSWORD"] = "secret"
        try:
            auth = AuthManager()
            state = {"authenticated": False}
            # AUTH itself is allowed even when not authenticated
            result = dispatch(self.store, ["AUTH"],
                              client_state=state, auth_manager=auth)
            assert b"ERR" in result
        finally:
            del os.environ["PYROCACHE_PASSWORD"]

    def test_auth_not_required(self):
        os.environ.pop("PYROCACHE_PASSWORD", None)
        auth = AuthManager()
        assert not auth.required
