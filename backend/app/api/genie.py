from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.auth import get_current_user
from app.agent.genie import chat_with_genie
from app.models import User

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
):
    try:
        response = await chat_with_genie(
            message=request.message,
            access_token=credentials.credentials,
            conversation_id=request.conversation_id,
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