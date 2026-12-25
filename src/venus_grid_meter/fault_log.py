"""Logs faults of a source only when its condition changes, not every second."""

import logging


class FaultLog:
    def __init__(self, source: str) -> None:
        self._source = source
        self._is_faulty = False

    def failed(self, error: Exception) -> None:
        if not self._is_faulty:
            logging.warning("%s failed: %s: %s", self._source, type(error).__name__, error)
        self._is_faulty = True

    def succeeded(self) -> None:
        if self._is_faulty:
            logging.info("%s works again", self._source)
        self._is_faulty = False
