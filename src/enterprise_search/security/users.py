"""Simulated users for v1 (defined in configs/acl.yaml). Real SSO/JWT is a deferred upgrade."""

from __future__ import annotations

from dataclasses import dataclass

from enterprise_search.security.acl import acl_filter
from enterprise_search.security.acl_policy import AclPolicy, load_policy


class UnknownUserError(KeyError):
    """Raised when a user id is not in the directory. Unknown means no access, never a default."""


@dataclass(frozen=True)
class User:
    user_id: str
    groups: tuple[str, ...]

    @property
    def acl(self) -> dict:
        """The retrieval filter for this user, to pass as `acl=` to any retriever."""
        return acl_filter(list(self.groups))


class UserDirectory:
    def __init__(self, users: dict[str, list[str]]) -> None:
        self._users: dict[str, User] = {}
        for user_id, groups in users.items():
            if not groups:
                raise ValueError(f"user '{user_id}' has no groups")
            self._users[user_id] = User(user_id, tuple(sorted(set(groups))))

    @classmethod
    def from_policy(cls, policy: AclPolicy | None = None) -> UserDirectory:
        return cls((policy or load_policy()).users)

    def get(self, user_id: str) -> User:
        try:
            return self._users[user_id]
        except KeyError:
            raise UnknownUserError(user_id) from None

    def all(self) -> list[User]:
        return list(self._users.values())
