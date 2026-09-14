from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from alice_pc.app import create_app
from alice_pc.commands import Action, pairing_code, parse_command
from alice_pc.config import Settings
from alice_pc.controller import ControlError, Controller
from alice_pc.models import AliceEnvelope, AliceReply, AliceRequest, AliceSession, AliceUser
from alice_pc.service import SkillService
from alice_pc.store import Store

SETTINGS = Settings(skill_id="test-skill", webhook_secret="local-test-only-" * 3)


def envelope(
    command: str,
    message_id: int = 1,
    *,
    user: str | None = "owner",
    session: str = "session-1",
) -> AliceEnvelope:
    return AliceEnvelope(
        version="1.0",
        session=AliceSession(
            skill_id=SETTINGS.skill_id,
            session_id=session,
            message_id=message_id,
            user=AliceUser(user_id=user) if user else None,
        ),
        request=AliceRequest(type="SimpleUtterance", command=command),
    )


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "state.sqlite3")


@pytest.fixture
def controller() -> Mock:
    return Mock(spec=Controller, dry_run=False, execute=Mock(return_value="Команда отправлена."))


@pytest.fixture
def service(store: Store, controller: Mock) -> SkillService:
    assert store.pair("owner", store.new_pairing_code())
    return SkillService(store, controller)


def test_http_pair_execute_and_duplicate_after_restart(store: Store) -> None:
    controller = Mock(spec=Controller, dry_run=False)
    controller.execute.return_value = "Команда отправлена."
    app = create_app(SETTINGS, store, controller)
    url = f"/alice/{SETTINGS.webhook_secret}"
    code = store.new_pairing_code()
    pairing = envelope(f"подключи компьютер {' '.join(code)}", 0)
    with TestClient(app) as client:
        first = client.post(url, json=pairing.model_dump())
        assert first.status_code == 200
        assert "Компьютер подключён" in first.json()["response"]["text"]
        assert client.post(url, json=pairing.model_dump()).json() == first.json()
        command = envelope("Открой браузер!")
        response = client.post(url, json=command.model_dump())
        assert response.status_code == 200
        assert response.json() == {
            "version": "1.0",
            "response": {"text": "Команда отправлена.", "end_session": False},
        }
    restarted = create_app(SETTINGS, Store(store.path), controller)
    with TestClient(restarted) as client:
        assert client.post(url, json=command.model_dump()).json() == response.json()
    controller.execute.assert_called_once_with(parse_command("открой браузер"))


def test_http_auth_and_validation(store: Store, controller: Mock) -> None:
    with TestClient(create_app(SETTINGS, store, controller)) as client:
        url = f"/alice/{SETTINGS.webhook_secret}"
        body = envelope("громче").model_dump()
        assert client.post("/alice/wrong", json=body).status_code == 404
        wrong_skill = envelope("громче")
        wrong_skill.session.skill_id = "different-skill"
        assert client.post(url, json=wrong_skill.model_dump()).status_code == 403
        assert client.post(url, content=b"{").status_code == 400
        assert client.post(url, json={"version": "2.0"}).status_code == 400
        assert client.post(url, content=b" " * 65_537).status_code == 413
        assert client.get("/health").json() == {"status": "ok", "mode": "live"}
        assert client.get("/docs").status_code == 404
        assert client.get(url).status_code == 405
    controller.execute.assert_not_called()


def test_anonymous_and_other_account_cannot_execute(
    service: SkillService, controller: Mock
) -> None:
    assert "Войдите" in service.handle(envelope("громче", user=None)).response.text
    assert "другому аккаунту" in service.handle(envelope("громче", user="other")).response.text
    request = envelope("громче")
    request.request.type = "ButtonPressed"
    service.handle(request)
    controller.execute.assert_not_called()


def test_unpaired_user_cannot_execute(store: Store, controller: Mock) -> None:
    service = SkillService(store, controller)
    assert "подключи компьютер" in service.handle(envelope("открой браузер")).response.text
    controller.execute.assert_not_called()


def test_pairing_expiration_attempt_limit_and_owner_reset(store: Store) -> None:
    with patch("alice_pc.store.time.time", return_value=1000):
        expired_code = store.new_pairing_code()
    with patch("alice_pc.store.time.time", return_value=1601):
        assert not store.pair("owner", expired_code)
    code = store.new_pairing_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert not store.pair("other", wrong)
    assert not store.pair("owner", code)
    code = store.new_pairing_code()
    assert store.pair("owner", code)
    assert not store.pair("other", code)
    with pytest.raises(ValueError, match="replace-owner"):
        store.new_pairing_code()
    code = store.new_pairing_code(replace_owner=True)
    assert store.owner() is None
    assert store.pair("new-owner", code)
    assert Store(store.path).owner() == "new-owner"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("подключи компьютер 012345", "012345"),
        ("Подключи компьютер: ноль один два три четыре пять!", "012345"),
        ("подключи компьютер 0 1 2 3 4 5", "012345"),
        ("подключи компьютер 12345", None),
        ("подключи компьютер 1234567", None),
        ("подключи компьютер 12abc3", None),
    ],
)
def test_pairing_spoken_digits(text: str, expected: str | None) -> None:
    assert pairing_code(text) == expected


def test_lock_requires_confirmation_and_runs_once(service: SkillService, controller: Mock) -> None:
    assert "Нет команды" in service.handle(envelope("да", 1)).response.text
    prompt = service.handle(envelope("заблокируй экран", 2))
    assert "подтверждаю" in prompt.response.text
    controller.execute.assert_not_called()
    assert "Нет команды" in service.handle(envelope("да", 1, session="other")).response.text
    confirmed = service.handle(envelope("подтверждаю", 3))
    assert service.handle(envelope("подтверждаю", 3)) == confirmed
    controller.execute.assert_called_once_with(parse_command("заблокируй экран"))
    assert "Нет команды" in service.handle(envelope("подтверждаю", 4)).response.text


@pytest.mark.parametrize("cancel", ["отмена", "нет", "помощь", "неизвестная команда"])
def test_intervening_command_cancels_lock(
    service: SkillService, controller: Mock, cancel: str
) -> None:
    service.handle(envelope("заблокируй компьютер", 1))
    service.handle(envelope(cancel, 2))
    assert "Нет команды" in service.handle(envelope("подтверждаю", 3)).response.text
    controller.execute.assert_not_called()


def test_lock_confirmation_expires(service: SkillService, controller: Mock) -> None:
    with patch("alice_pc.store.time.time", return_value=1000):
        service.handle(envelope("заблокируй компьютер", 1))
    with patch("alice_pc.store.time.time", return_value=1031):
        assert "Нет команды" in service.handle(envelope("подтверждаю", 2)).response.text
    controller.execute.assert_not_called()


@pytest.mark.parametrize(
    "command", ["запусти cmd", "открой браузер && calc", "удали файлы", "выключи компьютер"]
)
def test_unknown_and_composite_commands_do_not_execute(
    service: SkillService, controller: Mock, command: str
) -> None:
    assert "Не поняла" in service.handle(envelope(command)).response.text
    controller.execute.assert_not_called()


def test_error_is_spoken_without_retrying(service: SkillService, controller: Mock) -> None:
    controller.execute.side_effect = ControlError("Система не выполнила команду.")
    result = service.handle(envelope("громче"))
    assert "не выполнила" in result.response.text
    assert service.handle(envelope("громче")) == result
    controller.execute.assert_called_once()


def test_busy_service_returns_immediately(service: SkillService, controller: Mock) -> None:
    with service.lock:
        assert "занят" in service.handle(envelope("громче")).response.text
    controller.execute.assert_not_called()
    service.handle(envelope("громче"))
    controller.execute.assert_called_once()


def test_help_exit_and_new_session_command(service: SkillService, controller: Mock) -> None:
    assert len(service.handle(envelope("помощь", 0)).response.text) <= 1024
    assert service.handle(envelope("хватит", 1)).response.end_session
    service.handle(envelope("открой калькулятор", 0, session="new-session"))
    assert controller.execute.call_args.args[0].action == Action.CALCULATOR


def test_crash_after_acceptance_does_not_replay(service: SkillService, store: Store) -> None:
    with patch.object(service, "dispatch", side_effect=RuntimeError("simulated crash")):
        with pytest.raises(RuntimeError):
            service.handle(envelope("громче"))
    controller = Mock(spec=Controller)
    restarted = SkillService(Store(store.path), controller)
    assert "уже принята" in restarted.handle(envelope("громче")).response.text
    controller.execute.assert_not_called()


def test_full_dry_run_http_flow(store: Store) -> None:
    assert store.pair("owner", store.new_pairing_code())
    with TestClient(create_app(SETTINGS, store, Controller(dry_run=True))) as client:
        url = f"/alice/{SETTINGS.webhook_secret}"
        for index, command in enumerate(
            ["открой браузер", "громче", "пауза", "заблокируй экран", "подтверждаю"]
        ):
            response = client.post(url, json=envelope(command, index).model_dump())
            parsed = AliceReply.model_validate(response.json())
            if command == "заблокируй экран":
                assert "тридцати секунд" in parsed.response.text
            else:
                assert "Проверка без выполнения" in parsed.response.text
