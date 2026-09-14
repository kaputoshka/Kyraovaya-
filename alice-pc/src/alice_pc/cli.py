import argparse
import platform
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn

from alice_pc.app import create_app
from alice_pc.config import DEFAULT_CONFIG, initialize, load_settings
from alice_pc.controller import Controller
from alice_pc.store import Store


def setup(path: Path) -> None:
    if path.exists():
        settings = load_settings(path)
        print("Используются ранее сохранённые настройки.")
    else:
        skill_id = input("ID навыка из адреса страницы Яндекс Диалогов: ").strip()
        settings = initialize(path, skill_id)
    domain = input("Постоянный HTTPS-адрес из панели ngrok: ").strip().rstrip("/")
    parsed = urlsplit(domain)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Нужен адрес вида https://ваш-домен.ngrok-free.app без пути и параметров.")
    print(f"\nWebhook URL для Яндекс Диалогов:\n{domain}/alice/{settings.webhook_secret}")
    print("\nЗапустите start.cmd и сохраните Webhook URL в настройках навыка.")
    print("Когда откроете чат с навыком, запустите pair.cmd для получения кода.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Управление компьютером через Яндекс Алису")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="Мастер разовой настройки Windows")
    init = commands.add_parser("init", help="Создать настройки")
    init.add_argument("--skill-id", required=True, help="Идентификатор навыка из Яндекс Диалогов")
    pair = commands.add_parser("pair", help="Получить код привязки на 10 минут")
    pair.add_argument("--replace-owner", action="store_true")
    serve = commands.add_parser("serve", help="Запустить обработчик")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument(
        "--dry-run", action="store_true", help="Только отвечать, не выполнять команды"
    )
    commands.add_parser("webhook-path", help="Показать секретный путь для Webhook URL")
    args = parser.parse_args()
    try:
        if args.command == "setup":
            setup(args.config)
            return
        if args.command == "init":
            initialize(args.config, args.skill_id)
            print("Настройки созданы. Получите код: alice-pc pair")
            return
        settings = load_settings(args.config)
        if args.command == "webhook-path":
            print(f"/alice/{settings.webhook_secret}")
            return
        store = Store(args.config.with_suffix(".sqlite3"))
        if args.command == "pair":
            code = store.new_pairing_code(replace_owner=args.replace_owner)
            print("Скажите Алисе: подключи компьютер " + " ".join(code))
            print("Код действует 10 минут; максимум 5 попыток.")
        else:
            if not args.dry_run and platform.system() != "Windows":
                raise ValueError("Запуск без --dry-run доступен только в Windows.")
            app = create_app(settings, store, Controller(dry_run=args.dry_run))
            print(
                "Режим: "
                + ("проверка без выполнения" if args.dry_run else "управление компьютером")
            )
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Ошибка настройки: {exc}\n")


if __name__ == "__main__":
    main()
