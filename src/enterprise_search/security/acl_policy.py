"""Deterministic ACL assignment for the simulated enterprise (configs/acl.yaml).

This decides WHICH groups a document gets. The retrieval-time RULE (who may see what) stays in
security/acl.py. Keeping them separate means the policy can change without touching the rule.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import yaml

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[3] / "configs" / "acl.yaml"


@dataclass(frozen=True)
class AclPolicy:
    groups: dict[str, str]  # group_id -> description
    dataset_groups: dict[str, str]  # dataset -> department group
    shared_group: str
    shared_percent: int
    users: dict[str, list[str]]  # simulated user_id -> groups

    def groups_for(self, doc_id: str) -> list[str]:
        """Groups allowed to see `doc_id`. Same input always gives the same output."""
        dataset = doc_id.split(":", 1)[0]
        if dataset not in self.dataset_groups:
            # Fail loudly: a silently unprotected or invisible dataset is worse than a crash.
            raise ValueError(f"no ACL mapping for dataset '{dataset}' (doc_id={doc_id})")
        groups = [self.dataset_groups[dataset]]
        if self._in_shared_slice(doc_id):
            groups.append(self.shared_group)
        return groups

    def _in_shared_slice(self, doc_id: str) -> bool:
        bucket = int(hashlib.sha256(doc_id.encode()).hexdigest()[:8], 16) % 100
        return bucket < self.shared_percent


def load_policy(path: Path = DEFAULT_POLICY_PATH) -> AclPolicy:
    raw = yaml.safe_load(Path(path).read_text())
    groups: dict[str, str] = raw["groups"]
    dataset_groups: dict[str, str] = raw["dataset_groups"]
    shared = raw["shared_slice"]
    users: dict[str, list[str]] = raw["users"]

    used = set(dataset_groups.values()) | {shared["group"]}
    for user_groups in users.values():
        used |= set(user_groups)
    unknown = used - set(groups)
    if unknown:
        raise ValueError(f"ACL config uses undefined groups: {sorted(unknown)}")
    if not 0 <= shared["percent"] <= 100:
        raise ValueError("shared_slice.percent must be between 0 and 100")

    return AclPolicy(
        groups=groups,
        dataset_groups=dataset_groups,
        shared_group=shared["group"],
        shared_percent=shared["percent"],
        users=users,
    )
