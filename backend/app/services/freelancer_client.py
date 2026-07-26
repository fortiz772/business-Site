"""Real Freelancer.com API calls for the Business Development Agent.

Freelancer.com's public self-serve API (https://developers.freelancer.com)
genuinely supports what this agent needs: browsing active projects (leads)
and placing bids. Authentication is via the OAuth2 access token in the
`Freelancer-OAuth-V1` header (not a Bearer Authorization header — that's
Freelancer's own convention, distinct from LinkedIn/Google).
"""
from __future__ import annotations

from typing import Any

import httpx

_API_BASE = "https://www.freelancer.com/api"


class FreelancerError(Exception):
    pass


def _headers(access_token: str) -> dict[str, str]:
    return {"Freelancer-OAuth-V1": access_token}


def get_self_id(access_token: str) -> int:
    response = httpx.get(f"{_API_BASE}/users/0.1/self/", headers=_headers(access_token), timeout=15.0)
    if response.status_code >= 400:
        raise FreelancerError(f"Freelancer self-lookup failed: {response.status_code} {response.text[:300]}")
    user_id = response.json().get("result", {}).get("id")
    if not user_id:
        raise FreelancerError("Freelancer self-lookup response had no user id")
    return user_id


def list_active_projects(access_token: str, *, limit: int = 10) -> list[dict[str, Any]]:
    response = httpx.get(
        f"{_API_BASE}/projects/0.1/projects/active/",
        params={"limit": limit, "compact": "true"},
        headers=_headers(access_token),
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise FreelancerError(f"Freelancer active-projects failed: {response.status_code} {response.text[:300]}")
    data = response.json()
    return data.get("result", {}).get("projects", [])


def place_bid(
    access_token: str, *, project_id: int, bidder_id: int, amount: float, period_days: int, description: str
) -> dict[str, Any]:
    response = httpx.post(
        f"{_API_BASE}/projects/0.1/bids/",
        json={
            "project_id": project_id,
            "bidder_id": bidder_id,
            "amount": amount,
            "period": period_days,
            "description": description,
        },
        headers=_headers(access_token),
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise FreelancerError(f"Freelancer bid submission failed: {response.status_code} {response.text[:300]}")
    return response.json().get("result", {})
