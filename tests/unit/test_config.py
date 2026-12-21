from pathlib import Path

from osvitni.config import load_config


def test_empty_values_from_env_example_mean_defaults(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", "")
    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("ALERTS_IN_UA_TOKEN", "  abc  ")
    cfg = load_config(str(tmp_path))
    assert cfg["DATABASE_PATH"] == str(Path(tmp_path) / "osvitni.sqlite3")
    assert cfg["SECRET_KEY"] == "dev"
    assert cfg["ALERTS_IN_UA_TOKEN"] == "abc"


def test_set_values_win(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "other.sqlite3"))
    assert load_config(str(tmp_path))["DATABASE_PATH"] == str(tmp_path / "other.sqlite3")
