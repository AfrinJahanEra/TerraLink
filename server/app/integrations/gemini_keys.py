"""Several Gemini API keys, tried in turn: GEMINI_API_KEY first, then GEMINI_FALLBACK_API_KEYS.

A free key runs out of quota for the minute or the day. When Gemini answers 429 (quota), or refuses the key itself (not
valid, disabled, not allowed), the same request goes out again with the next key. Any other error (Gemini overloaded,
the network down, a reply that does not parse) is raised at once: another key would not change it, and the caller
decides what follows (a retry, the local model, the fixed template).

Quotas belong to a Google Cloud project, not to a key: keys made in the same project run out together.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

log = logging.getLogger("terralink.gemini")

T = TypeVar("T")

# The key that answered last, per model and list of keys. Every client made from the same settings shares it, so a new
# request starts with a key that still has quota instead of spending a call on one that ran out.
_last_good: dict[tuple[str, tuple[str, ...]], int] = {}


def is_key_problem(error: BaseException) -> bool:
    """True when another key could succeed: this key's quota is used up, or Gemini refused the key."""
    from google.genai import errors

    if not isinstance(error, errors.APIError):
        return False
    if error.code in (401, 403, 429):
        return True
    said = f"{error.status or ''} {error.message or ''}".lower()
    return error.code == 400 and ("api key" in said or "api_key" in said)


def _new_client(key: str) -> Any:
    from google import genai

    return genai.Client(api_key=key)


class GeminiKeys:
    """Runs one Gemini request with each key in turn, starting from the key that answered last.

    `client` is one client for every key (tests); `make_client` makes the client of one key (tests with several keys).
    """

    def __init__(
        self,
        keys: str | Sequence[str],
        *,
        model: str,
        client: Any = None,
        make_client: Callable[[str], Any] | None = None,
    ):
        listed = [keys] if isinstance(keys, str) else list(keys)
        self.keys = list(dict.fromkeys(key.strip() for key in listed if key and key.strip()))
        if not self.keys:
            raise ValueError("At least one Gemini API key is needed.")
        self.model = model
        if make_client is not None:
            self._make_client = make_client
        elif client is not None:
            self._make_client = lambda _key: client
        else:
            self._make_client = _new_client
        self._clients: dict[str, Any] = {}

    def _client(self, key: str) -> Any:
        if key not in self._clients:
            self._clients[key] = self._make_client(key)
        return self._clients[key]

    def call(self, request: Callable[[Any], T]) -> T:
        """request(client) with each key until one answers. The last key's error is raised when none does."""
        count = len(self.keys)
        remembered = (self.model, tuple(self.keys))
        start = _last_good.get(remembered, 0) % count
        for step in range(count):
            index = (start + step) % count
            try:
                result = request(self._client(self.keys[index]))
            except Exception as error:
                if step == count - 1 or not is_key_problem(error):
                    raise
                code = getattr(error, "code", "?")
                log.warning("Gemini key %d of %d was refused (%s); trying the next key", index + 1, count, code)
                continue
            _last_good[remembered] = index
            return result
        raise AssertionError("unreachable: the loop returns or raises")
