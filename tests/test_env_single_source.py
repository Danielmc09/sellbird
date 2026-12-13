"""A key saved in the panel is the one Sellbird reads, with no restart and
even when Docker's env_file left the same key empty."""
from sellbird import config


def test_panel_env_beats_empty_inherited_value(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("BRAVE_API_KEY=abc1234567890\nHUNTER_API_KEY=\n")
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setenv("BRAVE_API_KEY", "")
    monkeypatch.setenv("HUNTER_API_KEY", "keep-me")
    env = config.load_env()
    assert env.brave_api_key == "abc1234567890"
    assert env.hunter_api_key == "keep-me"  # an empty line in the file never erases a value
