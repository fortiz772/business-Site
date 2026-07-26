"""Real Plaid Link integration for the Portfolio Agent.

Uses the operator's own Plaid `client_id`/`secret` — never bundled with
this repo, see README.md "Connecting Plaid". Plaid's free Sandbox
environment (`ACC_PLAID_ENV=sandbox`, the default) lets you exercise this
entire flow with Plaid's fake test institutions and no real bank account.

Plaid gives real READ access to investment holdings/balances — it has no
trade-execution API. `propose_trade`/`execute_trade` on the Portfolio
Agent remain a documented placeholder pending a trading-capable brokerage
API; see app/agents/specialists/portfolio_agent.py.
"""
from __future__ import annotations

import os
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.connection import ServiceConnection
from app.services import connection_credentials


class PlaidError(Exception):
    pass


def _client():
    settings = get_settings()
    if not settings.plaid_enabled:
        raise PlaidError("Plaid is disabled (set ACC_PLAID_ENABLED=true)")

    client_id = os.environ.get(settings.plaid_client_id_env_var)
    secret = os.environ.get(settings.plaid_secret_env_var)
    if not (client_id and secret):
        raise PlaidError(
            f"Plaid not configured: set {settings.plaid_client_id_env_var} and "
            f"{settings.plaid_secret_env_var} (see README.md 'Connecting Plaid')."
        )

    import plaid
    from plaid.api import plaid_api

    host = plaid.Environment.Sandbox if settings.plaid_env == "sandbox" else plaid.Environment.Production
    configuration = plaid.Configuration(host=host, api_key={"clientId": client_id, "secret": secret})
    return plaid_api.PlaidApi(plaid.ApiClient(configuration))


def create_link_token(*, user_id: str) -> str:
    from plaid.model.country_code import CountryCode
    from plaid.model.link_token_create_request import LinkTokenCreateRequest
    from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
    from plaid.model.products import Products

    client = _client()
    request = LinkTokenCreateRequest(
        client_name="Personal Agent Command Center",
        language="en",
        country_codes=[CountryCode("US")],
        user=LinkTokenCreateRequestUser(client_user_id=user_id),
        products=[Products("investments")],
    )
    response = client.link_token_create(request)
    return response.link_token


def exchange_public_token(db: Session, *, user_id: str, agent_id: str, public_token: str) -> ServiceConnection:
    from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

    client = _client()
    response = client.item_public_token_exchange(ItemPublicTokenExchangeRequest(public_token=public_token))
    access_token = response.access_token
    item_id = response.item_id

    connection = db.execute(
        select(ServiceConnection).where(ServiceConnection.user_id == user_id, ServiceConnection.provider == "plaid")
    ).scalar_one_or_none()
    if connection is None:
        connection = ServiceConnection(user_id=user_id, owner_agent_id=agent_id, provider="plaid")
        db.add(connection)

    connection.owner_agent_id = agent_id
    connection.read_scopes = ["investments"]

    connection_credentials.store_tokens(
        db,
        connection,
        access_token=access_token,
        external_account_label=f"Plaid item {item_id[:8]}...",
        provider_metadata={"item_id": item_id, "env": get_settings().plaid_env},
    )
    return connection


def get_investment_holdings(access_token: str) -> dict[str, Any]:
    from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest

    client = _client()
    response = client.investments_holdings_get(InvestmentsHoldingsGetRequest(access_token=access_token))
    accounts_by_id = {a.account_id: a for a in response.accounts}
    securities_by_id = {s.security_id: s for s in response.securities}

    holdings = []
    for h in response.holdings:
        security = securities_by_id.get(h.security_id)
        account = accounts_by_id.get(h.account_id)
        holdings.append(
            {
                "account_name": account.name if account else None,
                "ticker": getattr(security, "ticker_symbol", None) if security else None,
                "security_name": getattr(security, "name", None) if security else None,
                "quantity": h.quantity,
                "institution_value": h.institution_value,
                "institution_price": h.institution_price,
            }
        )

    total_value = sum(h["institution_value"] or 0 for h in holdings)
    return {"holdings": holdings, "total_value_usd": total_value, "source": "plaid_investments_api"}
