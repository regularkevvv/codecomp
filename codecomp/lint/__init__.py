"""Wiki linting operations."""

from codecomp.lint.agentic import AgenticLintResult, agentic_lint_wiki
from codecomp.lint.rules import LintProposal, lint_wiki

__all__ = ["AgenticLintResult", "LintProposal", "agentic_lint_wiki", "lint_wiki"]
