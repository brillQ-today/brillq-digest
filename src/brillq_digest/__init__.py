"""brillQ Digest: compact, exact descriptions of tables and time series for language models."""

from __future__ import annotations

__version__ = "0.1.0"

from .load import load_table
from .series import digest_series, digest_table_series, profile_series, render_series
from .table import digest_table, profile_table, render_table
from .tokens import BudgetWarning, TokenCounter, count_tokens, token_counter

__all__ = [
    "BudgetWarning",
    "TokenCounter",
    "__version__",
    "count_tokens",
    "digest_series",
    "digest_table",
    "digest_table_series",
    "load_table",
    "profile_series",
    "profile_table",
    "render_series",
    "render_table",
    "token_counter",
]
