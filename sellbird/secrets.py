"""Secret store: the system keychain, with .env values as a read fallback.

Sign-ins and passwords for extra sending inboxes must never land in SQLite
or plain files, so they live in the macOS Keychain, Windows Credential
Manager or Secret Service (via `keyring`). A headless box (Linux CI, Docker)
has no keychain: reads fall back to environment values when a caller names
one, and writes raise one plain error instead of a keyring traceback.

A home can bring its own backend (``Home.secret_backend``, anything with
keyring's get_password / set_password): tests use MemorySecretBackend, and a
server running several workspaces brings one per workspace. A hosted home
never falls back to the machine's own keychain.

There is no delete here on purpose: nothing in the engine removes a
credential.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path

import keyring
import keyring.errors

from sellbird.workspace_home import current_home

SERVICE = "sellbird"

_REF = re.compile(r"^[a-z0-9:_-]{1,128}$")
_KEYRING_ERRORS = (keyring.errors.KeyringError,)


KEY_ENV = "SELLBIRD_SECRET_KEY"
_FILE_NAME = "secrets.enc"
_KEY_FILE_NAME = "secrets.key"


class FileSecretBackend:
    """Encrypted file for machines with no keychain (Docker, headless Linux).

    Values live in ``data/secrets.enc``, encrypted with Fernet (AES-128-CBC +
    HMAC). The key comes from ``SELLBIRD_SECRET_KEY`` (any passphrase; keep it
    in the environment file, outside the data volume) or, if that is unset,
    from ``data/secrets.key`` created with mode 0600 on first use. Nothing is
    ever written in plain text and nothing goes in the repository.
    """

    def __init__(self, data_dir: Path, env: Mapping[str, str] | None = None) -> None:
        self._dir = Path(data_dir)
        self._env = os.environ if env is None else env

    def _fernet(self, create: bool):
        from cryptography.fernet import Fernet

        phrase = (self._env.get(KEY_ENV) or "").strip()
        if phrase:
            digest = hashlib.sha256(phrase.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
        key_path = self._dir / _KEY_FILE_NAME
        if key_path.exists():
            return Fernet(key_path.read_bytes().strip())
        if not create:
            return None
        self._dir.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(key)
        return Fernet(key)

    def _load(self) -> dict[str, str]:
        path = self._dir / _FILE_NAME
        if not path.exists():
            return {}
        fernet = self._fernet(create=False)
        if fernet is None:
            return {}
        try:
            return json.loads(fernet.decrypt(path.read_bytes()).decode("utf-8"))
        except Exception:  # wrong key or damaged file: behave as "nothing stored"
            return {}

    def get_password(self, service: str, ref: str) -> str | None:
        return self._load().get(f"{service}:{ref}")

    def set_password(self, service: str, ref: str, value: str) -> None:
        data = self._load()
        data[f"{service}:{ref}"] = value
        fernet = self._fernet(create=True)
        blob = fernet.encrypt(json.dumps(data).encode("utf-8"))
        self._dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self._dir, prefix=".secrets.")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(blob)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._dir / _FILE_NAME)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def __repr__(self) -> str:
        return "FileSecretBackend()"

    __str__ = __repr__


class SecretStoreUnavailable(Exception):
    """No keychain here. The message is safe to show to a user."""

    def __init__(self, hosted: bool = False) -> None:
        super().__init__(
            "This workspace has no secret storage configured."
            if hosted
            else "No secret storage is available here, so this sign-in can't be stored safely."
        )


class SecretStoreLocked(SecretStoreUnavailable):
    """A keychain exists but is locked or refused the request."""

    def __init__(self) -> None:
        Exception.__init__(
            self, "Your system keychain is locked or refused the request. Unlock it and try again.")


def _check_ref(ref: str) -> None:
    if not isinstance(ref, str) or not _REF.match(ref):
        raise ValueError("secret ref must match ^[a-z0-9:_-]{1,128}$")


class MemorySecretBackend:
    """In-memory backend with keyring's get/set/delete_password. No persistence."""

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, ref: str) -> str | None:
        return self._data.get((service, ref))

    def set_password(self, service: str, ref: str, value: str) -> None:
        self._data[(service, ref)] = value

    def delete_password(self, service: str, ref: str) -> None:
        self._data.pop((service, ref), None)

    def __repr__(self) -> str:
        return "MemorySecretBackend()"

    __str__ = __repr__


class SecretStore:
    """The backend and env resolve per call, from the current home, unless
    passed explicitly (an explicit one always wins)."""

    def __init__(self, backend=None, env: Mapping[str, str] | None = None):
        self._explicit_backend = backend
        self._explicit_env = env

    @property
    def _backend(self):
        if self._explicit_backend is not None:
            return self._explicit_backend
        home = current_home()
        if home.secret_backend is not None:
            return home.secret_backend
        if home.hosted:
            raise SecretStoreUnavailable(hosted=True)
        return keyring  # the module itself has get/set_password

    @property
    def _env(self) -> Mapping[str, str]:
        if self._explicit_env is not None:
            return self._explicit_env
        return {} if current_home().hosted else os.environ

    def get(self, ref: str, env_var: str | None = None) -> str | None:
        _check_ref(ref)
        try:
            value = self._backend.get_password(SERVICE, ref)
        except (SecretStoreUnavailable, *_KEYRING_ERRORS):
            value = None
        if value:
            return value
        file_backend = self._file_backend()
        if file_backend is not None:
            value = file_backend.get_password(SERVICE, ref)
            if value:
                return value
        if env_var:
            return self._env.get(env_var) or None
        return None

    def set(self, ref: str, value: str) -> None:
        _check_ref(ref)
        backend = self._backend
        try:
            backend.set_password(SERVICE, ref, value)
        except (keyring.errors.NoKeyringError, keyring.errors.InitError):
            # No keychain (Docker, headless): use the encrypted file instead.
            file_backend = self._file_backend()
            if file_backend is None:
                # `from None`: the traceback never carries the value around.
                raise SecretStoreUnavailable(hosted=current_home().hosted) from None
            try:
                file_backend.set_password(SERVICE, ref, value)
            except OSError:
                raise SecretStoreUnavailable(hosted=False) from None
        except keyring.errors.KeyringError:
            raise SecretStoreLocked() from None

    def _file_backend(self):
        """The encrypted-file fallback: only for the machine's own default
        keychain (never a home's own backend, never a hosted home)."""
        if self._explicit_backend is not None:
            return None
        home = current_home()
        if home.secret_backend is not None or home.hosted:
            return None
        return FileSecretBackend(home.data_dir, self._explicit_env)

    def available(self) -> bool:
        try:
            self._backend.get_password(SERVICE, "probe")
        except (SecretStoreUnavailable, *_KEYRING_ERRORS):
            return self._file_backend() is not None
        return True

    def __repr__(self) -> str:
        return f"SecretStore(service={SERVICE!r})"

    __str__ = __repr__
