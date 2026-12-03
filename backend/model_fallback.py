"""Bounded same-provider model fallback for transient provider failures."""
import logging
import re
import time

logger = logging.getLogger(__name__)


def retryable_model_error(error):
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        for code in (getattr(error, "code", None), getattr(error, "status_code", None), getattr(getattr(error, "response", None), "status_code", None)):
            if str(code) in {"404", "408", "429", "500", "502", "503", "504"}:
                return True
            if str(code) in {"401", "403", "400"}:
                return False
        if re.search(r"\b(?:404|429|500|502|503|504)\s+(?:UNAVAILABLE|NOT_FOUND|RESOURCE_EXHAUSTED|INTERNAL|BAD_GATEWAY|DEADLINE_EXCEEDED)", str(error), re.I):
            return True
        if isinstance(error, TimeoutError) or re.search(r"\b(?:timed out|timeout|deadline exceeded)\b", str(error), re.I):
            return True
        error = error.__cause__ or error.__context__
    return False


class ModelFallback:
    def __init__(self, names, factory, retries=1):
        self.names = list(dict.fromkeys(names))[:3]
        self.factory = factory
        self.used_model = None
        self.retries = max(0, min(2, retries))

    def invoke(self, messages):
        # Prefer the most recent successful model for subsequent calls in this request.
        names = ([self.used_model] if self.used_model else []) + [n for n in self.names if n != self.used_model]
        last_error = None
        for name in names:
            for attempt in range(self.retries + 1):
                try:
                    response = self.factory(name).invoke(messages)
                    self.used_model = name
                    return response
                except Exception as exc:
                    if not retryable_model_error(exc):
                        raise
                    last_error = exc
                    # A missing model or exhausted quota should switch immediately.
                    if attempt == self.retries or re.search(r"\b(?:404|429)\b", str(exc)):
                        break
                    delay = 2 ** attempt
                    logger.warning("AI model %s unavailable; retrying in %ss", name, delay)
                    time.sleep(delay)
            logger.warning("AI model %s unavailable; checking configured alternates", name)
        if last_error:
            raise last_error
        raise ValueError("No AI models configured")
