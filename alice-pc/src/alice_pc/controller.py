import ctypes
import os
import platform
import subprocess

from alice_pc.commands import Action, Command

URLS = {
    Action.BROWSER: "https://ya.ru",
    Action.YANDEX: "https://ya.ru",
    Action.YOUTUBE: "https://www.youtube.com",
    Action.MUSIC: "https://music.yandex.ru",
}

MEDIA_KEYS = {
    Action.VOLUME_UP: 0xAF,
    Action.VOLUME_DOWN: 0xAE,
    Action.MUTE: 0xAD,
    Action.MEDIA_TOGGLE: 0xB3,
    Action.NEXT: 0xB0,
    Action.PREVIOUS: 0xB1,
}


class ControlError(Exception):
    pass


def send_windows_action(action: Action) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    if action == Action.LOCK:
        user32.LockWorkStation.argtypes = []
        user32.LockWorkStation.restype = ctypes.c_int
        if not user32.LockWorkStation():
            raise ctypes.WinError(ctypes.get_last_error())
        return
    key = MEDIA_KEYS[action]
    user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint, ctypes.c_void_p]
    user32.keybd_event.restype = None
    user32.keybd_event(key, 0, 0, None)
    user32.keybd_event(key, 0, 2, None)


class Controller:
    def __init__(self, *, dry_run: bool = False):
        self.dry_run = dry_run
        self.children: list[subprocess.Popen[bytes]] = []

    def execute(self, command: Command) -> str:
        if self.dry_run:
            return f"Проверка без выполнения: {command.description}."
        if platform.system() != "Windows":
            raise ControlError("Управление доступно в Windows. На других ОС используйте dry-run.")
        self.children = [child for child in self.children if child.poll() is None]
        try:
            if command.action in URLS:
                os.startfile(URLS[command.action])
            elif command.action == Action.CALCULATOR:
                self.children.append(
                    subprocess.Popen(
                        ["calc.exe"],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                )
            else:
                send_windows_action(command.action)
        except OSError as exc:
            raise ControlError(
                "Система не выполнила команду. Проверьте разрешения и установленные приложения."
            ) from exc
        return f"Отправлена команда: {command.description}."
