"""State management for deduplication."""

from __future__ import annotations

import hashlib
import json
import logging
import os

from typing import Optional

logger = logging.getLogger(__name__)


class StateManager:
    """Manages state for deduplication using a JSON file."""

    def __init__(self, state_path: str) -> None:
        self.state_path = state_path
        self._state: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        """Load state from file."""
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, encoding="utf-8") as f:
                    self._state = json.load(f)
                logger.info("Loaded state from %s with %d entries", self.state_path, len(self._state))
            except (OSError, json.JSONDecodeError) as e:
                logger.warning("Failed to load state file %s: %s", self.state_path, e)
                self._state = {}
        else:
            logger.info("State file %s does not exist, starting fresh", self.state_path)
            self._state = {}

    def _save(self) -> None:
        """Save state to file."""
        try:
            # Ensure directory exists
            dir_path = os.path.dirname(self.state_path)
            if dir_path:
                os.makedirs(dir_path, exist_ok=True)

            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False, indent=2)
            logger.debug("Saved state to %s", self.state_path)
        except OSError as e:
            logger.error("Failed to save state file %s: %s", self.state_path, e)
            raise

    @staticmethod
    def compute_hash(payload_dict: dict) -> str:
        """Compute SHA256 hash of canonical JSON representation."""
        canonical = json.dumps(payload_dict, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def is_duplicate(self, issue: str, payload_hash: str) -> bool:
        """Check if this issue + hash has been processed before."""
        stored_hash = self._state.get(issue)
        return stored_hash == payload_hash

    def record(self, issue: str, payload_hash: str) -> None:
        """Record a processed issue with its hash."""
        self._state[issue] = payload_hash
        self._save()
        logger.debug("Recorded issue %s with hash %s", issue, payload_hash[:16])

    def get_hash(self, issue: str) -> Optional[str]:
        """Get stored hash for an issue."""
        return self._state.get(issue)

    def clear(self) -> None:
        """Clear all state (for testing)."""
        self._state = {}
        self._save()
