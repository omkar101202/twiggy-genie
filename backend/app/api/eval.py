"""POST /api/eval/token (required contract): {"diet", "allergens", "city", "budget"} -> {"token": "..."}.
No login needed. Each call creates a new test user; see services/eval_users.py."""
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, StrictInt, StrictStr
from sqlalchemy.orm import Session as Db

from app.api.deps import DbDep
from app.services import eval_users

router = APIRouter(prefix="/api/eval")


class EvalTokenIn(BaseModel):
    # Extra fields are ignored rather than refused, so a slightly different test body still works.
    model_config = ConfigDict(extra="ignore")
    diet: StrictStr
    allergens: list[StrictStr] = []
    city: StrictStr
    budget: StrictInt | None = None


@router.post("/token")
def eval_token(body: EvalTokenIn, db: Db = DbDep) -> dict:
    return eval_users.create_eval_user(db, body.diet, body.allergens, body.city, body.budget)
