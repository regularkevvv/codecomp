"""Distillation interfaces for promoting raw memory into durable knowledge."""

from codecomp.distill.cognee_adapter import CogneeDistiller
from codecomp.distill.runner import distill_wiki

__all__ = ["CogneeDistiller", "distill_wiki"]
