"""Universal Schema, Form, App Scaffolder & Code Generator Studio."""

from galaxy.codegen.generators import SUPPORTED_TARGETS, generate_code
from galaxy.codegen.scaffold import scaffold_app, scaffold_doctype

__all__ = ["SUPPORTED_TARGETS", "generate_code", "scaffold_app", "scaffold_doctype"]
