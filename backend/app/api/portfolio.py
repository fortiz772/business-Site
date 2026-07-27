"""Read-only portfolio summary and trade-proposal REST surface consumed by
the dashboard's Portfolio page. Wraps the same impl functions as the
Portfolio Agent's tool-calling path (app/agents/specialists/
portfolio_agent.py) so it's reachable directly over HTTP instead of only
through the Chief of Staff's loop — proposing a trade here still only ever
creates an ApprovalRequest; it can never execute one.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.agents.permissions import PermissionDenied
from app.agents.specialists.portfolio_agent import get_portfolio_summary_impl, propose_trade_impl
from app.api.deps import get_current_user_id, get_db
from app.models.enums import AgentId
from app.services.plaid_client import PlaidError

router = APIRouter(prefix="/portfolio", tags=["portfolio"])

_NOT_CONNECTED = {
    "connected": False,
    "holdings": [],
    "message": "No brokerage/investment account is connected yet — connect one via Plaid in Connections.",
}


@router.get("/summary")
def portfolio_summary(db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        return get_portfolio_summary_impl(db, user_id=user_id, agent_id=AgentId.PORTFOLIO.value)
    except PermissionDenied:
        return _NOT_CONNECTED
    except PlaidError as exc:
        raise HTTPException(503, str(exc)) from exc


class ProposeTradeIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=10)
    side: Literal["buy", "sell"]
    quantity: float = Field(gt=0)
    order_type: Literal["market", "limit"]
    limit_price: float | None = Field(default=None, gt=0)

    @field_validator("ticker")
    @classmethod
    def _normalize_ticker(cls, v: str) -> str:
        return v.strip().upper()

    @model_validator(mode="after")
    def _limit_requires_price(self):
        if self.order_type == "limit" and self.limit_price is None:
            raise ValueError("limit_price is required when order_type is 'limit'")
        return self


@router.post("/trade")
def propose_trade(body: ProposeTradeIn, db: Session = Depends(get_db), user_id: str = Depends(get_current_user_id)):
    try:
        return propose_trade_impl(
            db,
            user_id=user_id,
            agent_id=AgentId.PORTFOLIO.value,
            ticker=body.ticker,
            side=body.side,
            quantity=body.quantity,
            order_type=body.order_type,
            limit_price=body.limit_price,
        )
    except PermissionDenied as exc:
        raise HTTPException(403, str(exc)) from exc
