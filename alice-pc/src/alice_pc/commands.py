import re
from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    BROWSER = "browser"
    YANDEX = "yandex"
    YOUTUBE = "youtube"
    MUSIC = "music"
    CALCULATOR = "calculator"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"
    MEDIA_TOGGLE = "media_toggle"
    NEXT = "next"
    PREVIOUS = "previous"
    LOCK = "lock"


@dataclass(frozen=True)
class Command:
    action: Action
    description: str


COMMANDS: dict[Action, tuple[str, tuple[str, ...]]] = {
    Action.BROWSER: ("открыть браузер", ("открой браузер", "запусти браузер")),
    Action.YANDEX: ("открыть Яндекс", ("открой яндекс",)),
    Action.YOUTUBE: ("открыть YouTube", ("открой ютуб", "открой youtube", "открой ютьюб")),
    Action.MUSIC: (
        "открыть Яндекс Музыку",
        ("открой музыку", "включи музыку", "открой яндекс музыку"),
    ),
    Action.CALCULATOR: ("открыть калькулятор", ("открой калькулятор", "запусти калькулятор")),
    Action.VOLUME_UP: ("увеличить громкость", ("громче", "увеличь громкость", "сделай громче")),
    Action.VOLUME_DOWN: ("уменьшить громкость", ("тише", "уменьши громкость", "сделай тише")),
    Action.MUTE: ("переключить отключение звука", ("переключи звук", "без звука")),
    Action.MEDIA_TOGGLE: (
        "нажать воспроизведение/паузу",
        ("пауза", "продолжи воспроизведение", "плей пауза"),
    ),
    Action.NEXT: ("переключить на следующий трек", ("следующий трек", "следующая песня")),
    Action.PREVIOUS: ("переключить на предыдущий трек", ("предыдущий трек", "предыдущая песня")),
    Action.LOCK: (
        "заблокировать экран",
        ("заблокируй компьютер", "заблокируй экран", "заблокируй ноутбук"),
    ),
}

ALIASES = {
    phrase: Command(action, description)
    for action, (description, phrases) in COMMANDS.items()
    for phrase in phrases
}

DIGITS = {
    "ноль": "0",
    "нуль": "0",
    "один": "1",
    "одна": "1",
    "два": "2",
    "две": "2",
    "три": "3",
    "четыре": "4",
    "пять": "5",
    "шесть": "6",
    "семь": "7",
    "восемь": "8",
    "девять": "9",
}

HELP = (
    "Скажите: открой браузер, открой ютуб, открой музыку, открой калькулятор, "
    "громче, тише, переключи звук, пауза, следующий трек или заблокируй компьютер. "
    "Пауза и переключи звук работают как кнопки-переключатели. Для выхода скажите хватит."
)


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[.,!?:;]", " ", text.casefold().replace("ё", "е")).split())


def parse_command(text: str) -> Command | None:
    return ALIASES.get(normalize(text))


def pairing_code(text: str) -> str | None:
    normalized = normalize(text)
    prefix = "подключи компьютер "
    if not normalized.startswith(prefix):
        return None
    parts = normalized.removeprefix(prefix).split()
    code = "".join(DIGITS.get(part, part) for part in parts)
    return code if re.fullmatch(r"[0-9]{6}", code) else None
