"""Tests for state management."""

import os
import tempfile
from collections.abc import Generator

import pytest

from app.state import StateManager


@pytest.fixture
def temp_state_file() -> Generator[str, None, None]:
    """Create a temporary state file."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        temp_path = f.name
    yield temp_path
    if os.path.exists(temp_path):
        os.unlink(temp_path)


class TestStateManager:
    """Tests for StateManager."""

    def test_compute_hash_deterministic(self) -> None:
        payload = {"issue": "12345", "data": "test"}
        hash1 = StateManager.compute_hash(payload)
        hash2 = StateManager.compute_hash(payload)
        assert hash1 == hash2

    def test_compute_hash_different_for_different_payload(self) -> None:
        hash1 = StateManager.compute_hash({"issue": "12345"})
        hash2 = StateManager.compute_hash({"issue": "12346"})
        assert hash1 != hash2

    def test_compute_hash_order_independent(self) -> None:
        hash1 = StateManager.compute_hash({"a": 1, "b": 2})
        hash2 = StateManager.compute_hash({"b": 2, "a": 1})
        assert hash1 == hash2

    def test_new_state_file(self, temp_state_file: str) -> None:
        # Remove file so it starts fresh
        if os.path.exists(temp_state_file):
            os.unlink(temp_state_file)

        manager = StateManager(temp_state_file)
        assert not manager.is_duplicate("12345", "somehash")

    def test_record_and_check_duplicate(self, temp_state_file: str) -> None:
        manager = StateManager(temp_state_file)

        assert not manager.is_duplicate("12345", "hash123")
        manager.record("12345", "hash123")
        assert manager.is_duplicate("12345", "hash123")

    def test_different_hash_not_duplicate(self, temp_state_file: str) -> None:
        manager = StateManager(temp_state_file)

        manager.record("12345", "hash123")
        assert not manager.is_duplicate("12345", "hash456")

    def test_persistence(self, temp_state_file: str) -> None:
        # Write with first manager
        manager1 = StateManager(temp_state_file)
        manager1.record("12345", "hash123")

        # Read with second manager
        manager2 = StateManager(temp_state_file)
        assert manager2.is_duplicate("12345", "hash123")

    def test_get_hash(self, temp_state_file: str) -> None:
        manager = StateManager(temp_state_file)

        assert manager.get_hash("12345") is None
        manager.record("12345", "hash123")
        assert manager.get_hash("12345") == "hash123"

    def test_clear(self, temp_state_file: str) -> None:
        manager = StateManager(temp_state_file)

        manager.record("12345", "hash123")
        assert manager.is_duplicate("12345", "hash123")

        manager.clear()
        assert not manager.is_duplicate("12345", "hash123")
