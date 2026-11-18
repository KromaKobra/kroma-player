"""Conservative redaction at the persistence boundary; never accepts search text."""
import re
from pathlib import Path

_URL = re.compile(r'\b(?:[a-z][a-z0-9+.-]*://|www\.)\S+', re.I)
_SECRET = re.compile(r"\b[\w.-]*(?:token|secret|password|passwd|authorization|api[_-]?key|key)[\w.-]*[\"']?\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)", re.I)
_QUOTED_PATH = re.compile(r'''(["'])(?:[A-Za-z]:[\\/]|/|\\\\).*?\1''')
_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|/|\\\\)[^\s\"'<>|,;]+")


def sanitize(value, *, vault=None, sensitive=()):
    text = str(value or '')
    # Redact before truncation, including the entire supplied query/filter value.
    for secret in sorted((str(v) for v in sensitive if v), key=len, reverse=True):
        text = re.sub(re.escape(secret), '<redacted>', text, flags=re.I)
    text = _QUOTED_PATH.sub('<path>', text)
    for path, label in ((vault, '<vault>'), (Path.home(), '<home>')):
        if path:
            text = text.replace(str(path), label).replace(str(path).replace('\\', '/'), label)
    text = _URL.sub('<url>', text)
    text = _SECRET.sub('<secret>', text)
    text = re.sub(r'\bBearer\s+\S+', '<secret>', text, flags=re.I)
    text = _PATH.sub('<path>', text)
    text = ''.join(c if c.isprintable() else ' ' for c in text)
    return text[:300]
