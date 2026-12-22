"""Routes for MCP access tokens. Login cookie only: a bearer token can never create or list tokens."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, StrictStr
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep, current_user
from app.db.models import User
from app.services import tokens

router = APIRouter(prefix="/api/tokens")


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: StrictStr | None = None


@router.get("")
def list_tokens(user: User = Depends(current_user), db: Db = DbDep) -> list[dict]:
    return tokens.list_tokens(db, user.id)


@router.post("", status_code=201)
def create_token(body: TokenIn | None = None, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return tokens.create(db, user.id, body.label if body else None)


@router.delete("/{token_id}")
def revoke_token(token_id: str, user: User = Depends(current_user), db: Db = DbDep) -> dict:
    return tokens.revoke(db, user.id, token_id)
