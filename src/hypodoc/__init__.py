"""Public HypoDoc validation API."""

from hypodoc.api import ValidationMode, validate_path, validate_text
from hypodoc.conformance import conformance_manifest_resource
from hypodoc.protocol import ValidationResult
from hypodoc.negotiation import NegotiationResult, negotiate, negotiate_capabilities
from hypodoc.registry import (
    check_registry_documents,
    load_registry,
    registry_digest,
    registry_document_section,
    registry_resource,
)

__all__ = [
    "ValidationMode",
    "ValidationResult",
    "NegotiationResult",
    "check_registry_documents",
    "conformance_manifest_resource",
    "load_registry",
    "registry_digest",
    "registry_document_section",
    "registry_resource",
    "negotiate",
    "negotiate_capabilities",
    "validate_path",
    "validate_text",
]

__version__ = "0.2.0rc1"
