"""Message formatting for Telegram."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from app.schemas import Prediction

logger = logging.getLogger(__name__)


def parse_iso_datetime(iso_str: Optional[str]) -> Optional[datetime]:
    """Parse ISO datetime string to datetime object."""
    if not iso_str:
        return None
    try:
        # Handle various ISO formats
        iso_str = iso_str.replace("Z", "+00:00")
        return datetime.fromisoformat(iso_str)
    except ValueError:
        return None


def format_telegram_message(issue: str, predictions: list[Prediction], template: Optional[str] = None) -> str:
    """
    Format predictions into a Telegram message using a template.
    
    Default Template Placeholders:
    - {issue}: The issue number
    - {predictions}: Validated list of predictions
    - {time}: ISO timestamp or max update time
    """
    if template is None:
        # Fallback default
        template = (
            "🎲 **Canada-28 预测更新**\n"
            "📌 期号：**{issue}**\n\n"
            "{predictions}\n\n"
            "⏰ 更新时间：{time}"
        )

    # Format predictions list
    pred_lines = []
    max_updated: Optional[datetime] = None

    for pred in predictions:
        p = pred.prediction
        line = f"• {pred.algorithm_name}：{p.big_small_cn}/{p.odd_even_cn}（{p.big_small}/{p.odd_even}）"
        pred_lines.append(line)

        # Track latest update time
        updated = parse_iso_datetime(pred.updated_at)
        if updated and (max_updated is None or updated > max_updated):
            max_updated = updated

    predictions_str = "\n".join(pred_lines)

    # Format time
    if max_updated:
        time_str = max_updated.strftime("%Y-%m-%d %H:%M:%S")
    else:
        time_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Apply template
    # Using format() allows {key} substitution.
    # We need to be careful if the user provides braces that aren't keys.
    # For now, simple format.
    try:
        return template.format(
            issue=issue,
            predictions=predictions_str,
            time=time_str
        )
    except KeyError as e:
        logger.error("Template key error: %s", e)
        return f"Error formatting message: missing key {e}\n\nPredictions:\n{predictions_str}"
    except Exception as e:
        logger.error("Template formatting error: %s", e)
        return f"Error formatting message: {e}\n\nPredictions:\n{predictions_str}"
