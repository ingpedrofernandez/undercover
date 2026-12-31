"""Access tokens for the tests, signed with a key of their own."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

DANA = "dana.whitfield@undercover.example"
MARCUS = "marcus.oyelaran@undercover.example"
KEY_ID = "test-key"
AGENT_KEY = "the-agents-test-key"
KEY = ec.generate_private_key(ec.SECP256R1())
OTHER_KEY = ec.generate_private_key(ec.SECP256R1())


class StubKeys:
    """Stands in for PyJWKClient, holding the one public key the tests sign with."""

    def get_signing_key_from_jwt(self, token: str) -> jwt.PyJWK:
        """Return the public key named by the token's header."""
        if jwt.get_unverified_header(token).get("kid") != KEY_ID:
            raise jwt.PyJWKClientError("No key matches the token")
        public = json.loads(ECAlgorithm.to_jwk(KEY.public_key()))
        return jwt.PyJWK(public | {"kid": KEY_ID}, algorithm="ES256")


def claims(email: str = DANA, **changes: Any) -> dict[str, Any]:
    """Return a valid token's claims, with any changes."""
    expires = datetime.now(UTC) + timedelta(hours=1)
    valid = {"sub": "user-1", "aud": "authenticated", "email": email, "exp": expires}
    return valid | changes


def token(email: str = DANA, **changes: Any) -> str:
    """Return a valid access token for an email, with any changes to its claims."""
    return jwt.encode(
        claims(email, **changes), KEY, algorithm="ES256", headers={"kid": KEY_ID}
    )


def signed_in(email: str = DANA) -> dict[str, str]:
    """Return the headers of a request from a signed-in handler."""
    return {"Authorization": f"Bearer {token(email)}"}
