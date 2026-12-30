
import json

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.api.auth import get_current_user
from app.agent.genie import (
    chat_with_genie,
    stream_chat_with_genie,
)
from app.core.database import get_db
from app.models import User
from app.services.preference_service import get_preference_context


router = APIRouter()
bearer_scheme = HTTPBearer()


class GenieChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    conversation_id: str = Field(min_length=1, max_length=100)


class GenieChatResponse(BaseModel):
    conversation_id: str
    response: str


@router.post("/genie/chat", response_model=GenieChatResponse)
async def genie_chat(
    request: GenieChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        preference_context = get_preference_context(
            db=db,
            user_id=current_user.id,
        )

        response = await chat_with_genie(
            message=request.message,
            access_token=credentials.credentials,
            conversation_id=request.conversation_id,
            preference_context=preference_context,
        )

        return GenieChatResponse(
            conversation_id=request.conversation_id,
            response=response,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/genie/chat/stream")
async def genie_chat_stream(
    request: GenieChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preference_context = get_preference_context(
        db=db,
        user_id=current_user.id,
    )

    async def event_generator():
        async for event in stream_chat_with_genie(
            message=request.message,
            access_token=credentials.credentials,
            conversation_id=request.conversation_id,
            preference_context=preference_context,
        ):
            event_type = event.pop("event")

            yield {
                "event": event_type,
                "data": json.dumps(event),
            }

    return EventSourceResponse(
        event_generator(),
        ping=15,
    )
