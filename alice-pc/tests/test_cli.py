from pathlib import Path
from unittest.mock import patch

import pytest

from alice_pc.cli import main, setup
from alice_pc.config import initialize, load_settings


def test_init_persists_secret_and_refuses_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "settings" / "config.json"
    created = initialize(path, "test-skill")
    assert load_settings(path) == created
    assert len(created.webhook_secret) >= 32
    with pytest.raises(FileExistsError):
        initialize(path, "other-skill")
    assert load_settings(path) == created


def test_setup_reuses_settings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "config.json"
    with patch("builtins.input", side_effect=["test-skill", "https://example.ngrok-free.app/"]):
        setup(path)
    secret = load_settings(path).webhook_secret
    assert f"https://example.ngrok-free.app/alice/{secret}" in capsys.readouterr().out
    with patch("builtins.input", return_value="https://example.ngrok-free.app"):
        setup(path)
    assert load_settings(path).webhook_secret == secret


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://example.com/path",
        "https://u:p@example.com",
        "https://x.test?q=1",
    ],
)
def test_setup_rejects_bad_webhook_base(tmp_path: Path, url: str) -> None:
    path = tmp_path / "config.json"
    initialize(path, "test-skill")
    with patch("builtins.input", return_value=url), pytest.raises(ValueError, match="Нужен адрес"):
        setup(path)


def test_serve_binds_loopback_and_disables_access_log(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    initialize(path, "test-skill")
    with (
        patch("sys.argv", ["alice-pc", "--config", str(path), "serve", "--dry-run"]),
        patch("alice_pc.cli.uvicorn.run") as run,
    ):
        main()
    assert run.call_args.kwargs == {"host": "127.0.0.1", "port": 8000, "access_log": False}
