"""The records claims refer to: policies, customers' earlier claims, and who is
signed in."""

import json

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from backend.auth import SignedIn
from backend.database import Database, customers
from backend.models import Handler, Policy, PreviousClaim
from backend.policies import find_policy

router = APIRouter(prefix="/api")


@router.get("/policies/{policy_id}", operation_id="get_policy")
def get_policy(policy_id: str, db: Database) -> Policy:
    """Get a policy: the plan, add-ons, purchase date, trip and travelers."""
    return find_policy(db, policy_id)


@router.get("/customers/{customer_id}/claims", operation_id="get_claim_history")
def get_claim_history(customer_id: str, db: Database) -> list[PreviousClaim]:
    """Get a customer's earlier claims, with the outcome and the amount paid."""
    record = db.execute(
        select(customers.c.record).where(customers.c.customer_id == customer_id)
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(404, f"Customer {customer_id} not found")
    return [PreviousClaim(**claim) for claim in json.loads(record)["previous_claims"]]


@router.get("/me", operation_id="get_signed_in_handler")
def get_signed_in_handler(handler: SignedIn) -> Handler:
    """Get the signed-in handler: their name, role and what they may do."""
    return handler
