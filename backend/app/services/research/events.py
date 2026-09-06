"""Yahoo Finance corporate-calendar normalization."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, date, datetime
from typing import Any

from app.domain.schemas.research import CorporateEvent

_ALLOWED_EVENT_TYPES = {
    "Dividend Date",
    "Ex-Dividend Date",
    "Earnings Date",
    "Earnings Timestamp Start",
    "Earnings Timestamp End",
    "Earnings Call Time",
}


def _event_date(value: Any) -> datetime | None:
    if hasattr(value, "to_pydatetime"):
        value = value.to_pydatetime()
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


class YahooEventsProvider:
    name = "yahoo_finance"

    async def get(self, symbol: str) -> list[CorporateEvent]:
        return await asyncio.to_thread(self._get_sync, symbol)

    @staticmethod
    def _get_sync(symbol: str) -> list[CorporateEvent]:
        try:
            from external.yahoo_finance.client import YahooFinanceClient

            data = YahooFinanceClient().fetch_calendar(symbol)
        except Exception:
            return []
        if data is None:
            return []
        raw: dict[str, Any] = data.to_dict() if hasattr(data, "to_dict") else dict(data)
        output: list[CorporateEvent] = []
        for key, value in raw.items():
            if key not in _ALLOWED_EVENT_TYPES:
                continue
            values = value if isinstance(value, dict) else {"value": value}
            for subkey, item in values.items():
                if item is None:
                    continue
                parsed_date = _event_date(item)
                title = key if subkey == "value" else f"{key}: {subkey}"
                event_id = hashlib.sha256(
                    f"{symbol}|{title}|{item}".encode()
                ).hexdigest()
                output.append(
                    CorporateEvent(
                        event_id=event_id,
                        symbol=symbol,
                        event_type=key,
                        event_date=parsed_date,
                        title=title,
                        source="Yahoo Finance",
                        importance="high" if "Earnings" in key else "normal",
                        metadata={"value": str(item)},
                    )
                )
        output.sort(
            key=lambda event: (
                event.event_date or datetime.max.replace(tzinfo=UTC)
            )
        )
        return output[:20]
