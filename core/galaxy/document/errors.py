"""Controlled failures raised by the document runtime."""


class DocumentError(RuntimeError):
    """Base document service failure."""


class DocumentValidationError(DocumentError, ValueError):
    """A document payload violates compiled metadata."""


class DocumentNotFoundError(DocumentError, LookupError):
    """The requested document does not exist."""


class DocumentConflictError(DocumentError):
    """The expected revision no longer matches stored state."""


class DocumentPermissionError(DocumentError, PermissionError):
    """The principal is not authorized for the operation."""


class DocumentStorageError(DocumentError):
    """The DocType has no supported document storage adapter."""
