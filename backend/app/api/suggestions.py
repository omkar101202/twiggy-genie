"""GET /api/suggestions/past-orders: the "Order again" chips. The rules live in services/suggestions.py."""
from fastapi import APIRouter, Depends

from app.api.deps import DbDep, cookie_or_token_user
from app.db.models import User
from app.services import suggestions

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])


@router.get("/past-orders")
def past_orders(user: User = Depends(cookie_or_token_user), db=DbDep) -> dict:
    return {"dishes": suggestions.past_order_dishes(db, user.id)}
