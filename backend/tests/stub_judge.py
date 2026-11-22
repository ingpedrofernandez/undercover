"""A stand-in for OpenRouter's client, answering the judge's questions."""

from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from typing import Any, Self

JUDGE_COST = 0.0002


def answer(
    score: float = 2.1,
    probabilities: dict[str, float] | None = None,
    same_grounds: float = 0.9,
    same_section: float = 0.2,
) -> SimpleNamespace:
    """Return a reply from Jev, most likely a B unless told otherwise."""
    likely = probabilities or {"0": 0.05, "1": 0.1, "2": 0.7, "3": 0.15}
    return SimpleNamespace(
        answers={
            "grade": SimpleNamespace(score=score, probabilities=likely),
            "same_grounds": SimpleNamespace(noul=same_grounds),
            "same_section": SimpleNamespace(noul=same_section),
        },
        usage=SimpleNamespace(cost=JUDGE_COST),
    )


class StubJudge:
    """Records each call to the judge and answers with reply."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.reply: Callable[[dict[str, Any]], Awaitable[Any]] = self.good
        self.alpha = SimpleNamespace(decisions=self)

    async def good(self, _: dict[str, Any]) -> SimpleNamespace:
        """Answer every call the same way."""
        return answer()

    async def create_async(self, **call: Any) -> Any:
        """Stand in for alpha.decisions.create_async."""
        self.calls.append(call)
        return await self.reply(call)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None
