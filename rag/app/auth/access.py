"""
What one user may do and find. The rules, in one place.

A user belongs to one workspace, and may read some of its groups. Every search takes that
Scope, made here from who is signed in: a request has no field for it.
"""

from uuid import UUID

from app.auth.users import User
from app.store.scope import Scope


class AccessDenied(Exception):
    """The user may not do this."""


def scope_of(user: User) -> Scope:
    try:
        workspace_id = UUID(user.tenant)
    except ValueError:
        raise AccessDenied("this user belongs to no workspace") from None
    return Scope(workspace_id, tuple(user.can_read()))


def require_admin(user: User) -> None:
    if not user.is_admin:
        raise AccessDenied("only an admin of the workspace may do this")
