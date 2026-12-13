"""Real-time PII redaction middleware for streaming voice transcripts, tools, and logs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s\-]?)?(?:\(?\d{2,4}\)?[\s\-]?)\d{3}[\s\-]?\d{4}\b")
CVV_RE = re.compile(r"(?i)\b(?:cvv|security\s+code)\s*(?:is|:)?\s*\d{3,4}\b")


@dataclass(frozen=True)
class RedactionResult:
    """Redacted text together with the number of PII spans removed."""

    text: str
    redaction_count: int


class PiiRedactionMiddleware:
    """Applies deterministic PII redaction before any transcript or log leaves memory."""

    def redact_text(self, text: str) -> RedactionResult:
        count = 0

        def _replace(pattern: re.Pattern[str], token: str, value: str) -> str:
            nonlocal count
            updated, n = pattern.subn(token, value)
            count += n
            return updated

        cleaned = text
        cleaned = _replace(EMAIL_RE, "[REDACTED_EMAIL]", cleaned)
        cleaned = _replace(SSN_RE, "[REDACTED_ID]", cleaned)
        cleaned = _replace(CARD_RE, "[REDACTED_CARD]", cleaned)
        cleaned = _replace(CVV_RE, "[REDACTED_CVV]", cleaned)
        cleaned = _replace(PHONE_RE, "[REDACTED_PHONE]", cleaned)
        return RedactionResult(text=cleaned, redaction_count=count)

    def redact_dict(self, payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        total = 0
        out: dict[str, Any] = {}
        for key, value in payload.items():
            if isinstance(value, str):
                res = self.redact_text(value)
                out[key] = res.text
                total += res.redaction_count
            elif isinstance(value, dict):
                nested, nested_count = self.redact_dict(value)
                out[key] = nested
                total += nested_count
            elif isinstance(value, list):
                cleaned_items: list[Any] = []
                for item in value:
                    if isinstance(item, str):
                        res = self.redact_text(item)
                        cleaned_items.append(res.text)
                        total += res.redaction_count
                    elif isinstance(item, dict):
                        nested, nested_count = self.redact_dict(item)
                        cleaned_items.append(nested)
                        total += nested_count
                    else:
                        cleaned_items.append(item)
                out[key] = cleaned_items
            else:
                out[key] = value
        return out, total
