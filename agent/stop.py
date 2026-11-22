"""The one signal that the round at work has been stopped."""

import threading

STOPPED = threading.Event()


class RoundStopped(Exception):
    """A claim agent in a round was about to call the model after a stop."""


def clear() -> None:
    """Start a stretch of a round's work with no stop signalled."""
    STOPPED.clear()


def signal() -> None:
    """Say that the round at work has been stopped."""
    STOPPED.set()


def is_stopped() -> bool:
    """Say whether the round at work has been stopped."""
    return STOPPED.is_set()
