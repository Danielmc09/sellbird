"""Sin llavero (Docker): las claves se guardan cifradas en un archivo, nunca en claro."""
import keyring
import keyring.errors
import pytest

from sellbird.secrets import FileSecretBackend, SecretStore, KEY_ENV
from sellbird import workspace_home


class NoKeyring:
    def get_password(self, s, r):
        raise keyring.errors.NoKeyringError()

    def set_password(self, s, r, v):
        raise keyring.errors.NoKeyringError()


def test_roundtrip_encrypted_with_generated_key(tmp_path):
    b = FileSecretBackend(tmp_path, env={})
    b.set_password("sellbird", "smtp:1", "clave-secreta-123")
    assert b.get_password("sellbird", "smtp:1") == "clave-secreta-123"
    assert b"clave-secreta-123" not in (tmp_path / "secrets.enc").read_bytes()
    assert oct((tmp_path / "secrets.key").stat().st_mode & 0o777) == "0o600"
    assert oct((tmp_path / "secrets.enc").stat().st_mode & 0o777) == "0o600"


def test_key_from_environment_needs_no_key_file(tmp_path):
    env = {KEY_ENV: "frase larga"}
    FileSecretBackend(tmp_path, env=env).set_password("sellbird", "a", "x")
    assert not (tmp_path / "secrets.key").exists()
    assert FileSecretBackend(tmp_path, env=env).get_password("sellbird", "a") == "x"
    # otra clave no puede leerlo
    assert FileSecretBackend(tmp_path, env={KEY_ENV: "otra"}).get_password("sellbird", "a") is None


def test_store_falls_back_to_file_when_no_keychain(tmp_path, monkeypatch):
    home = workspace_home.Home.for_root(tmp_path)
    nk = NoKeyring()
    monkeypatch.setattr(keyring, "get_password", nk.get_password)
    monkeypatch.setattr(keyring, "set_password", nk.set_password)
    with workspace_home.use_home(home):
        s = SecretStore(env={})
        s.set("smtp:9", "pw")
        assert s.get("smtp:9") == "pw"
        assert s.available()

