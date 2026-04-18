"""SwarmSpace source-adapter plugins.

Each plugin implements `SourceAdapter` from `base.py` and turns a source-specific
URL or file into a normalised `SourceArtifact` that the rest of the pipeline
treats uniformly.
"""

from .base import SourceAdapter, SourceArtifact, registry  # noqa: F401

# Registering side-effects.
from . import (  # noqa: F401
    generic_text,
    podcast,
    x_spaces,
    x_thread,
    youtube,
)
