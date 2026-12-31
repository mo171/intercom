from dataclasses import dataclass
from uuid import UUID

EVERYONE = "everyone"  # the group every chunk is in unless it says otherwise


@dataclass(frozen=True)
class Scope:
    """What one question may be answered from: one workspace, and groups inside it.

    Every search takes one, and there is no search without one. It is made from who is
    asking, never from what the request says."""

    workspace_id: UUID
    groups: tuple[str, ...] = (EVERYONE,)

    def __post_init__(self):
        if not isinstance(self.workspace_id, UUID):
            raise TypeError("a scope needs a workspace id")
        if not self.groups:
            raise ValueError("a scope needs at least one group")
