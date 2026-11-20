"""Stable ports that decouple OneCore AI from OneCore Digital Hub internals.

Adapters for the current OneCore identity, entitlement and knowledge services
can implement these protocols. A standalone product can supply different
adapters without changing agent orchestration.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence


@dataclass(frozen=True)
class AIPrincipal:
    subject: str
    workspace_id: str
    roles: tuple[str, ...]
    scopes: tuple[str, ...]
    branch_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnowledgeSource:
    source_id: str
    title: str
    content: str
    citation: str
    audience: str
    metadata: dict


class IdentityPort(Protocol):
    def resolve_principal(self, authorization: str) -> AIPrincipal: ...
    def authorize(self, principal: AIPrincipal, action: str, resource: str) -> bool: ...


class EntitlementPort(Protocol):
    def require_entitlement(self, principal: AIPrincipal, capability: str) -> None: ...


class KnowledgePort(Protocol):
    def search(self, principal: AIPrincipal, query: str, limit: int = 8) -> Sequence[KnowledgeSource]: ...


class IntegrationPort(Protocol):
    def execute(self, principal: AIPrincipal, operation: str, payload: dict, approval_id: str | None = None) -> dict: ...


class UsageBillingPort(Protocol):
    def record_usage(self, principal: AIPrincipal, model: str, input_tokens: int, output_tokens: int) -> None: ...
    def require_budget(self, principal: AIPrincipal, estimated_tokens: int) -> None: ...
