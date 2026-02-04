"""Tests for message formatter."""


from app.formatter import format_telegram_message, parse_iso_datetime
from app.schemas import Prediction, PredictionDetail


class TestParseIsoDatetime:
    """Tests for ISO datetime parsing."""

    def test_parse_standard_iso(self) -> None:
        result = parse_iso_datetime("2024-01-15T10:30:00")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
        assert result.hour == 10
        assert result.minute == 30

    def test_parse_iso_with_z(self) -> None:
        result = parse_iso_datetime("2024-01-15T10:30:00Z")
        assert result is not None
        assert result.year == 2024

    def test_parse_iso_with_offset(self) -> None:
        result = parse_iso_datetime("2024-01-15T10:30:00+08:00")
        assert result is not None
        assert result.year == 2024

    def test_parse_none(self) -> None:
        assert parse_iso_datetime(None) is None

    def test_parse_empty(self) -> None:
        assert parse_iso_datetime("") is None

    def test_parse_invalid(self) -> None:
        assert parse_iso_datetime("not a date") is None


class TestFormatTelegramMessage:
    """Tests for Telegram message formatting."""

    def test_single_prediction(self) -> None:
        predictions = [
            Prediction(
                issue="12345",
                algorithm_id="algo1",
                algorithm_name="算法一",
                prediction=PredictionDetail(
                    big_small="Big",
                    odd_even="Odd",
                    big_small_cn="大",
                    odd_even_cn="单",
                ),
                updated_at="2024-01-15T10:30:00",
            )
        ]

        message = format_telegram_message("12345", predictions)

        assert "Canada-28 预测更新" in message
        assert "12345" in message
        assert "算法一" in message
        assert "大/单" in message
        assert "Big/Odd" in message
        assert "2024-01-15 10:30:00" in message

    def test_multiple_predictions(self) -> None:
        predictions = [
            Prediction(
                issue="12345",
                algorithm_id="algo1",
                algorithm_name="算法一",
                prediction=PredictionDetail(
                    big_small="Big",
                    odd_even="Odd",
                    big_small_cn="大",
                    odd_even_cn="单",
                ),
                updated_at="2024-01-15T10:30:00",
            ),
            Prediction(
                issue="12345",
                algorithm_id="algo2",
                algorithm_name="算法二",
                prediction=PredictionDetail(
                    big_small="Small",
                    odd_even="Even",
                    big_small_cn="小",
                    odd_even_cn="双",
                ),
                updated_at="2024-01-15T10:35:00",
            ),
        ]

        message = format_telegram_message("12345", predictions)

        assert "算法一" in message
        assert "算法二" in message
        assert "大/单" in message
        assert "小/双" in message
        # Should use latest timestamp
        assert "2024-01-15 10:35:00" in message

    def test_no_updated_at(self) -> None:
        predictions = [
            Prediction(
                issue="12345",
                algorithm_id="algo1",
                algorithm_name="算法一",
                prediction=PredictionDetail(
                    big_small="Big",
                    odd_even="Odd",
                    big_small_cn="大",
                    odd_even_cn="单",
                ),
                updated_at=None,
            )
        ]

        message = format_telegram_message("12345", predictions)

        assert "Canada-28 预测更新" in message
        assert "更新时间" in message  # Should still have timestamp
