"""Line-by-line differences between two texts."""

from difflib import SequenceMatcher

from backend.models import DiffLine


def line_diff(before: str, after: str) -> list[DiffLine]:
    """Return the lines of both texts in order, each added, removed or unchanged."""
    old, new = before.splitlines(), after.splitlines()
    lines = []
    matcher = SequenceMatcher(None, old, new, autojunk=False)
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            lines += [
                DiffLine(kind="unchanged", text=text) for text in old[old_start:old_end]
            ]
            continue
        lines += [
            DiffLine(kind="removed", text=text) for text in old[old_start:old_end]
        ]
        lines += [DiffLine(kind="added", text=text) for text in new[new_start:new_end]]
    return lines
