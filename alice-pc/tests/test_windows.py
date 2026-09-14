from unittest.mock import Mock, call, patch

import pytest

from alice_pc.commands import Action, Command
from alice_pc.controller import MEDIA_KEYS, URLS, ControlError, Controller, send_windows_action


@pytest.mark.parametrize("action", list(Action))
def test_dry_run_never_calls_os(action: Action) -> None:
    with (
        patch("alice_pc.controller.os.startfile", create=True) as startfile,
        patch("alice_pc.controller.subprocess.Popen") as popen,
        patch("alice_pc.controller.send_windows_action") as native,
    ):
        assert "без выполнения" in Controller(dry_run=True).execute(Command(action, "проверка"))
    startfile.assert_not_called()
    popen.assert_not_called()
    native.assert_not_called()


@pytest.mark.parametrize(("action", "url"), list(URLS.items()))
def test_websites_use_default_windows_browser(action: Action, url: str) -> None:
    with (
        patch("alice_pc.controller.platform.system", return_value="Windows"),
        patch("alice_pc.controller.os.startfile", create=True) as startfile,
    ):
        Controller().execute(Command(action, "открыть сайт"))
    startfile.assert_called_once_with(url)


def test_calculator_uses_fixed_command_without_shell() -> None:
    with (
        patch("alice_pc.controller.platform.system", return_value="Windows"),
        patch("alice_pc.controller.subprocess.Popen") as popen,
    ):
        Controller().execute(Command(Action.CALCULATOR, "открыть калькулятор"))
    assert popen.call_args.args == (["calc.exe"],)
    assert not popen.call_args.kwargs.get("shell", False)


@pytest.mark.parametrize(("action", "key"), list(MEDIA_KEYS.items()))
def test_media_key_is_pressed_then_released(action: Action, key: int) -> None:
    library = Mock()
    with patch("alice_pc.controller.ctypes.WinDLL", create=True, return_value=library):
        send_windows_action(action)
    assert library.keybd_event.call_args_list == [call(key, 0, 0, None), call(key, 0, 2, None)]
    library.LockWorkStation.assert_not_called()


def test_lock_calls_native_api() -> None:
    library = Mock()
    library.LockWorkStation.return_value = 1
    with patch("alice_pc.controller.ctypes.WinDLL", create=True, return_value=library):
        send_windows_action(Action.LOCK)
    library.LockWorkStation.assert_called_once_with()
    library.keybd_event.assert_not_called()


def test_failed_native_lock_is_reported() -> None:
    library = Mock()
    library.LockWorkStation.return_value = 0
    with (
        patch("alice_pc.controller.platform.system", return_value="Windows"),
        patch("alice_pc.controller.ctypes.WinDLL", create=True, return_value=library),
        patch("alice_pc.controller.ctypes.get_last_error", create=True, return_value=5),
        patch("alice_pc.controller.ctypes.WinError", create=True, return_value=OSError("denied")),
        pytest.raises(ControlError, match="не выполнила"),
    ):
        Controller().execute(Command(Action.LOCK, "блокировка"))


def test_non_windows_rejected_before_actions() -> None:
    with patch("alice_pc.controller.platform.system", return_value="Linux"):
        with pytest.raises(ControlError, match="Windows"):
            Controller().execute(Command(Action.BROWSER, "браузер"))
