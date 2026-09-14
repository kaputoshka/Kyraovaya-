import hashlib
import threading

from alice_pc.commands import HELP, Action, normalize, pairing_code, parse_command
from alice_pc.controller import ControlError, Controller
from alice_pc.models import AliceEnvelope, AliceReply, reply
from alice_pc.store import Store


class SkillService:
    def __init__(self, store: Store, controller: Controller):
        self.store = store
        self.controller = controller
        self.lock = threading.Lock()

    def handle(self, envelope: AliceEnvelope) -> AliceReply:
        if not self.lock.acquire(blocking=False):
            return reply("Компьютер занят предыдущей командой. Повторите чуть позже.")
        try:
            return self.handle_serial(envelope)
        finally:
            self.lock.release()

    def handle_serial(self, envelope: AliceEnvelope) -> AliceReply:
        session = envelope.session
        if session.user is None:
            return reply("Войдите в аккаунт Яндекса, чтобы подключить компьютер.")
        user_id = session.user.user_id
        if envelope.request.type != "SimpleUtterance":
            return reply("Произнесите команду голосом или введите её текстом.")
        owner = self.store.owner()
        if owner and owner != user_id:
            return reply("Этот компьютер привязан к другому аккаунту Яндекса.")
        text = normalize(envelope.request.command)
        key = hashlib.sha256(
            f"{user_id}\0{session.session_id}\0{session.message_id}".encode()
        ).hexdigest()
        cached = self.store.cached(key)
        if cached:
            return AliceReply.model_validate_json(cached)
        if owner is None:
            code = pairing_code(text)
            if code and self.store.pair(user_id, code):
                result = reply("Компьютер подключён. " + HELP)
                self.store.cache(key, result.model_dump_json())
                return result
            if text.startswith("подключи компьютер"):
                return reply(
                    "Код не принят. Произнесите шесть цифр по одной. Код действует десять минут "
                    "и допускает пять попыток. Новый код получите командой alice-pc pair."
                )
            return reply(
                "На компьютере выполните alice-pc pair. "
                "Затем скажите: подключи компьютер, и шесть цифр кода по одной."
            )
        self.store.cache(
            key,
            reply(
                "Эта команда уже принята. Проверьте результат на компьютере перед повтором."
            ).model_dump_json(),
        )
        result = self.dispatch(text, session.session_id)
        self.store.cache(key, result.model_dump_json())
        return result

    def dispatch(self, text: str, session_id: str) -> AliceReply:
        if text in {"подтверждаю", "да", "подтвердить"}:
            if not self.store.consume_lock(session_id):
                return reply(
                    "Нет команды для подтверждения. Сначала попросите заблокировать экран."
                )
            command = parse_command("заблокируй экран")
        else:
            self.store.consume_lock(session_id)
            if text in {"отмена", "отмени", "нет"}:
                return reply("Действие отменено.")
            if text in {"хватит", "выход", "выйти", "до свидания"}:
                return reply("До встречи!", end_session=True)
            if text in {"", "помощь", "что ты умеешь", "команды"}:
                return reply(HELP)
            command = parse_command(text)
            if command and command.action == Action.LOCK:
                self.store.request_lock(session_id)
                return reply(
                    "Заблокировать экран? Скажите подтверждаю в течение тридцати секунд или отмена."
                )
        if command is None:
            return reply("Не поняла команду. Скажите помощь, чтобы узнать список команд.")
        try:
            return reply(self.controller.execute(command))
        except ControlError as exc:
            return reply(str(exc))
