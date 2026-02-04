"""Tests for webhook endpoint."""

import os
import tempfile
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Set environment variables before importing app
os.environ["TG_API_ID"] = "12345678"
os.environ["TG_API_HASH"] = "test_hash"
os.environ["TG_STRING_SESSION"] = "test_session"
os.environ["TG_TARGET"] = "-100123456789"
os.environ["WEBHOOK_TOKEN"] = "test_token_secret"
os.environ["LOG_LEVEL"] = "DEBUG"


@pytest.fixture
def temp_state_file() -> Generator[str, None, None]:
    """Create a temporary state file."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write("{}")
        temp_path = f.name
    os.environ["STATE_PATH"] = temp_path
    yield temp_path
    # Cleanup
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def mock_telegram() -> Generator[MagicMock, None, None]:
    """Mock Telegram client."""
    with patch("app.main.TelegramSender") as mock_class:
        mock_instance = MagicMock()
        mock_instance.start = AsyncMock()
        mock_instance.stop = AsyncMock()
        mock_instance.send_message = AsyncMock(
            return_value={"success": True, "error": None, "retry_after": None}
        )
        mock_instance.is_connected = True
        mock_class.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def client(temp_state_file: str, mock_telegram: MagicMock) -> Generator[TestClient, None, None]:
    """Create test client with mocked dependencies."""
    from app.config import reset_config

    reset_config()

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


class TestHealthEndpoint:
    """Tests for health check endpoint."""

    def test_health_returns_ok(self, client: TestClient) -> None:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"ok": True}


class TestWebhookEndpoint:
    """Tests for webhook endpoint."""

    def test_invalid_token_returns_404(self, client: TestClient) -> None:
        response = client.post(
            "/webhook/wrong_token",
            json={"issue": "12345", "predictions": []},
        )
        assert response.status_code == 404

    def test_valid_token_empty_predictions(
        self, client: TestClient, mock_telegram: MagicMock
    ) -> None:
        response = client.post(
            "/webhook/test_token_secret",
            json={"issue": "12345", "predictions": []},
        )
        assert response.status_code == 200
        assert response.json()["ok"] is True

    def test_valid_payload(
        self, client: TestClient, mock_telegram: MagicMock
    ) -> None:
        payload = {
            "issue": "12345",
            "predictions": [
                {
                    "issue": "12345",
                    "algorithm_id": "algo1",
                    "algorithm_name": "算法一",
                    "prediction": {
                        "big_small": "Big",
                        "odd_even": "Odd",
                        "big_small_cn": "大",
                        "odd_even_cn": "单",
                    },
                    "updated_at": "2024-01-15T10:30:00",
                }
            ],
        }

        response = client.post(
            "/webhook/test_token_secret",
            json=payload,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["ok"] is True
        assert data["skipped"] is False
        mock_telegram.send_message.assert_called_once()

    def test_duplicate_payload_skipped(
        self, client: TestClient, mock_telegram: MagicMock
    ) -> None:
        payload = {
            "issue": "12345",
            "predictions": [
                {
                    "issue": "12345",
                    "algorithm_id": "algo1",
                    "algorithm_name": "算法一",
                    "prediction": {
                        "big_small": "Big",
                        "odd_even": "Odd",
                        "big_small_cn": "大",
                        "odd_even_cn": "单",
                    },
                    "updated_at": "2024-01-15T10:30:00",
                }
            ],
        }

        # First request
        response1 = client.post("/webhook/test_token_secret", json=payload)
        assert response1.status_code == 200
        assert response1.json()["skipped"] is False

        # Second request with same payload
        response2 = client.post("/webhook/test_token_secret", json=payload)
        assert response2.status_code == 200
        assert response2.json()["skipped"] is True

        # Telegram should only be called once
        assert mock_telegram.send_message.call_count == 1

    def test_invalid_json_structure(self, client: TestClient) -> None:
        response = client.post(
            "/webhook/test_token_secret",
            json={"wrong": "structure"},
        )
        assert response.status_code == 422

    def test_missing_issue(self, client: TestClient) -> None:
        response = client.post(
            "/webhook/test_token_secret",
            json={"predictions": []},
        )
        assert response.status_code == 422

    def test_missing_predictions(self, client: TestClient) -> None:
        response = client.post(
            "/webhook/test_token_secret",
            json={"issue": "12345"},
        )
        assert response.status_code == 422


class TestPayloadSizeLimit:
    """Tests for payload size limits."""

    def test_large_content_length_rejected(self, client: TestClient) -> None:
        response = client.post(
            "/webhook/test_token_secret",
            json={"issue": "12345", "predictions": []},
            headers={"Content-Length": "999999999"},
        )
        assert response.status_code == 413
