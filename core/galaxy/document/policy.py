"""Authorization boundary for document operations."""

from __future__ import annotations

from typing import Any, Protocol

from galaxy.document.models import DocumentContext
from galaxy.model.compiler import CompiledMetaBundle


class AuthorizationPolicy(Protocol):
    def authorize(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
        document: Any = None,
    ) -> bool: ...

    def readable_fields(
        self, context: DocumentContext, bundle: CompiledMetaBundle
    ) -> tuple[str, ...]: ...

    def writable_fields(
        self, context: DocumentContext, bundle: CompiledMetaBundle
    ) -> tuple[str, ...]: ...


class DefaultAuthorizationPolicy:
    """Deny by default; system and Administrator contexts are trusted."""

    @staticmethod
    def _trusted(context: DocumentContext) -> bool:
        return context.system or context.principal == "Administrator"

    def authorize(self, context, action, bundle, document=None) -> bool:
        del action, bundle, document
        return self._trusted(context)

    def readable_fields(self, context, bundle) -> tuple[str, ...]:
        return bundle.readable_fields if self._trusted(context) else ()

    def writable_fields(self, context, bundle) -> tuple[str, ...]:
        return bundle.writable_fields if self._trusted(context) else ()
