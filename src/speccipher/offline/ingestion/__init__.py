"""Profile-driven local corpus ingestion adapters and runner."""

from .adapters import (
    AdapterRegistry,
    ChunkerAdapter,
    ExtractedUnit,
    ExtractionResult,
    ExtractorAdapter,
    ProjectionAdapter,
    default_registry,
)
from .profile import CompatibilityProfile, IngestionProfile, ProfileError, load_profile
from .runner import IngestionRunner, IngestionRunResult

__all__ = [
    "AdapterRegistry",
    "ChunkerAdapter",
    "CompatibilityProfile",
    "ExtractionResult",
    "ExtractedUnit",
    "ExtractorAdapter",
    "IngestionProfile",
    "IngestionRunResult",
    "IngestionRunner",
    "ProfileError",
    "ProjectionAdapter",
    "default_registry",
    "load_profile",
]
