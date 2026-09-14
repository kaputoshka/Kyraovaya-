from typing import Literal

from pydantic import BaseModel, Field


class AliceUser(BaseModel):
    user_id: str = Field(min_length=1, max_length=256)


class AliceSession(BaseModel):
    skill_id: str = Field(min_length=1, max_length=256)
    session_id: str = Field(min_length=1, max_length=256)
    message_id: int = Field(ge=0)
    user: AliceUser | None = None


class AliceRequest(BaseModel):
    type: str
    command: str = Field(default="", max_length=2048)


class AliceEnvelope(BaseModel):
    version: Literal["1.0"]
    session: AliceSession
    request: AliceRequest


class AliceResponse(BaseModel):
    text: str
    end_session: bool = False


class AliceReply(BaseModel):
    version: Literal["1.0"] = "1.0"
    response: AliceResponse


def reply(text: str, *, end_session: bool = False) -> AliceReply:
    return AliceReply(response=AliceResponse(text=text, end_session=end_session))
