"""POST /api/chat (talk to Genie, streamed) and GET /api/chat (reload the latest conversation).

Both accept the login cookie or a user's access token. Every check happens before streaming starts, so a
refusal (empty or long message, too fast, spend cap, no profile) is a normal JSON error.
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt, StrictStr

from app.api.deps import DbDep, cookie_or_token_user
from app.core.errors import AppError
from app.core.settings import get_settings
from app.db.models import User
from app.genie.llm import GeminiClient
from app.genie.turn import run_in_db, stream_turn
from app.services import chat

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: StrictStr | None = None
    new_conversation: StrictBool = False
    confirm_preview: StrictInt | None = None  # the reply id of the preview card whose Confirm was pressed
    reorder_dish: StrictStr | None = None  # an "Order again" chip's dish id; the shown text is written by the server


def get_llm() -> GeminiClient:
    """The model client from settings. Tests replace this with a scripted fake."""
    s = get_settings()
    if not (s.llm_api_key and s.llm_model):
        raise AppError("GENIE_NOT_CONFIGURED", "Genie isn't set up on this server.",
                       "Set LLM_API_KEY and LLM_MODEL in the environment.", status=503)
    return GeminiClient(s.llm_base_url, s.llm_api_key, [s.llm_model, s.llm_fallback_model], s.llm_timeout_seconds)


@router.get("")
def latest(user: User = Depends(cookie_or_token_user), db=DbDep):
    return chat.latest_conversation(db, user.id)


@router.post("")
async def send(body: ChatIn, request: Request, user: User = Depends(cookie_or_token_user), llm=Depends(get_llm)):
    app, user_id, confirm, reorder = request.app, user.id, body.confirm_preview, body.reorder_dish
    if body.message is None and confirm is None and reorder is None:
        if not body.new_conversation:
            chat.check_message(None)  # EMPTY_MESSAGE
        conv = await run_in_db(app, lambda db: chat.new_conversation(db, user_id))
        return {"conversation_id": str(conv.id), "messages": [], "pending": None}
    # Confirm on a card is saved as "Confirm", and a chip's text is written by the server, whatever text
    # came with them: only the card id or the dish id decides.
    message = (chat.CONFIRM_TEXT if confirm is not None else None if reorder is not None
               else chat.check_message(body.message))
    start = await run_in_db(app, lambda db: chat.start_turn(db, user_id, message, body.new_conversation, confirm,
                                                            reorder))
    return StreamingResponse(stream_turn(app, str(request.base_url), llm, start, start.message),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
