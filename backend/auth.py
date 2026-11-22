"""Who is signed in: a handler's Supabase access token, checked on every action."""

import os
from functools import cache, partial
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Connection, select

from backend.database import handlers, with_connection
from backend.models import Handler

ALGORITHMS = ["ES256", "RS256", "EdDSA"]
AUDIENCE = "authenticated"

bearer = HTTPBearer(auto_error=False)


@cache
def signing_keys() -> jwt.PyJWKClient:
    """Return the client for the Supabase project's public keys."""
    url = os.environ["VITE_SUPABASE_URL"]
    return jwt.PyJWKClient(f"{url}/auth/v1/.well-known/jwks.json")


def not_signed_in() -> HTTPException:
    """The refusal for a missing or invalid token."""
    return HTTPException(
        401, "Please sign in again", headers={"WWW-Authenticate": "Bearer"}
    )


def token_email(token: str) -> str:
    """Return the email in a valid access token, or raise a 401.

    A 503 says the keys couldn't be fetched, which says nothing about the token,
    so the dashboard keeps the handler signed in.
    """
    try:
        key = signing_keys().get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            key,
            algorithms=ALGORITHMS,
            audience=AUDIENCE,
            options={"require": ["exp", "email"]},
        )
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(503, "The sign-in service can't be reached") from error
    except jwt.PyJWTError as error:
        raise not_signed_in() from error
    return claims["email"]


def find_handler(email: str, db: Connection) -> Handler | None:
    """Return the handler with this email, if there is one."""
    row = db.execute(select(handlers).where(handlers.c.email == email))
    found = row.mappings().first()
    return None if found is None else Handler(**found)


async def signed_in_handler(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Handler:
    """Return the handler whose token this request carries, or raise a 401 or 403.

    It holds a connection only to look them up, so a route can then call the
    agent's service with none held.
    """
    if credentials is None:
        raise not_signed_in()
    email = await run_in_threadpool(token_email, credentials.credentials)
    handler = await with_connection(partial(find_handler, email))
    if handler is None:
        raise HTTPException(403, f"{email} is not a claims handler")
    return handler


SignedIn = Annotated[Handler, Depends(signed_in_handler)]


async def senior_handler(handler: SignedIn) -> Handler:
    """Return the signed-in handler if they can sign off over the limit."""
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't do this. Only a handler who can sign off payouts"
            " over the limit can.",
        )
    return handler


SeniorHandler = Annotated[Handler, Depends(senior_handler)]
