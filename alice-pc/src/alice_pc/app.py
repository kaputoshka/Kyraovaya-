import secrets

from fastapi import FastAPI, HTTPException, Request
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from alice_pc.config import Settings
from alice_pc.controller import Controller
from alice_pc.models import AliceEnvelope, AliceReply
from alice_pc.service import SkillService
from alice_pc.store import Store


def create_app(settings: Settings, store: Store, controller: Controller) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    service = SkillService(store, controller)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": "dry-run" if controller.dry_run else "live"}

    @app.post("/alice/{token}", response_model=AliceReply)
    async def webhook(token: str, request: Request) -> AliceReply:
        if not secrets.compare_digest(token.encode(), settings.webhook_secret.encode()):
            raise HTTPException(status_code=404)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 65_536:
                raise HTTPException(status_code=413)
        try:
            envelope = AliceEnvelope.model_validate_json(body)
        except ValidationError as exc:
            raise HTTPException(status_code=400, detail="Invalid Alice request") from exc
        if not secrets.compare_digest(
            envelope.session.skill_id.encode(), settings.skill_id.encode()
        ):
            raise HTTPException(status_code=403)
        return await run_in_threadpool(service.handle, envelope)

    return app
