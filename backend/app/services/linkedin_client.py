"""Real LinkedIn API calls for the Business Development Agent.

LinkedIn's self-serve OAuth ("Sign In with LinkedIn using OpenID Connect" +
"Share on LinkedIn") only grants identity (openid/profile/email) and the
ability to post as the authenticated member (w_member_social). It does
NOT include a jobs/leads search API — that requires a LinkedIn Talent or
Marketing Partner agreement that isn't available to arbitrary developers.
So this module only implements what's actually reachable: who am I, and
posting a UGC update. `scan_leads_impl` in business_development_agent.py
reports the leads limitation honestly instead of fabricating a feed.
"""
from __future__ import annotations

from typing import Any

import httpx

_API_BASE = "https://api.linkedin.com/v2"


class LinkedInError(Exception):
    pass


def get_member_urn(access_token: str) -> str:
    """OpenID Connect userinfo endpoint; `sub` is the member's LinkedIn ID."""
    response = httpx.get(
        f"{_API_BASE}/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise LinkedInError(f"LinkedIn userinfo failed: {response.status_code} {response.text[:300]}")
    sub = response.json().get("sub")
    if not sub:
        raise LinkedInError("LinkedIn userinfo response had no 'sub'")
    return f"urn:li:person:{sub}"


def create_ugc_post(access_token: str, *, author_urn: str, text: str) -> dict[str, Any]:
    body = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }
    response = httpx.post(
        f"{_API_BASE}/ugcPosts",
        json=body,
        headers={
            "Authorization": f"Bearer {access_token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "Content-Type": "application/json",
        },
        timeout=15.0,
    )
    if response.status_code >= 400:
        raise LinkedInError(f"LinkedIn post failed: {response.status_code} {response.text[:300]}")
    post_id = response.headers.get("x-restli-id") or response.json().get("id")
    return {"post_id": post_id}
