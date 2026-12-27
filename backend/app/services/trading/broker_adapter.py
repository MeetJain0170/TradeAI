"""Pluggable Broker Adapter architecture (Paper, Upstox v2 India, Alpaca US)."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Any


class BrokerAdapter(ABC):
    """Unified order execution interface across paper and live brokers."""

    name: str
    region: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Whether credentials are present for live routing."""

    @abstractmethod
    def status_summary(self) -> dict[str, Any]:
        """Return safe status metadata (never exposes secrets)."""

    def stage_bracket_order(
        self,
        *,
        symbol: str,
        side: str,
        quantity: int,
        entry_price: float,
        stop_loss: float | None = None,
        target_price: float | None = None,
        human_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Phase 5-ready HITL bracket order staging (never executes autonomously)."""
        if not human_confirmed:
            raise ValueError("Human-in-the-loop confirmation is mandatory before staging orders.")
        return {
            "broker": self.name,
            "region": self.region,
            "status": "STAGED_PAPER" if not self.is_configured() else "READY_FOR_DISPATCH",
            "symbol": symbol.strip().upper(),
            "side": side.strip().upper(),
            "quantity": int(quantity),
            "entry_price": round(float(entry_price), 2),
            "stop_loss": round(float(stop_loss), 2) if stop_loss else None,
            "target_price": round(float(target_price), 2) if target_price else None,
            "order_type": "BRACKET_GTT" if self.region == "IN" else "BRACKET",
        }


class PaperBrokerAdapter(BrokerAdapter):
    name = "paper_desk"
    region = "GLOBAL"

    def is_configured(self) -> bool:
        return True

    def status_summary(self) -> dict[str, Any]:
        return {
            "broker": "Paper Desk (PostgreSQL)",
            "mode": "PAPER",
            "region": "IN + US",
            "configured": True,
            "active": True,
        }


class ZerodhaKiteAdapter(BrokerAdapter):
    """Phase 5-ready Zerodha Kite Connect adapter for NSE/BSE GTT bracket orders."""

    name = "zerodha_kite"
    region = "IN"

    def is_configured(self) -> bool:
        return bool(
            os.getenv("KITE_API_KEY", "").strip()
            and os.getenv("KITE_ACCESS_TOKEN", "").strip()
        )

    def status_summary(self) -> dict[str, Any]:
        live = (
            os.getenv("TRADING_MODE", "paper").strip().lower() == "live"
            and self.is_configured()
        )
        return {
            "broker": "Zerodha Kite (NSE/BSE)",
            "mode": "LIVE" if live else "STANDBY",
            "region": "IN",
            "configured": self.is_configured(),
            "active": live,
        }


class UpstoxBrokerAdapter(BrokerAdapter):
    """Upstox v2 live order adapter for Indian NSE/BSE equities."""

    name = "upstox_v2"
    region = "IN"

    def is_configured(self) -> bool:
        return bool(os.getenv("UPSTOX_ACCESS_TOKEN", "").strip())

    def status_summary(self) -> dict[str, Any]:
        live = (
            os.getenv("TRADING_MODE", "paper").strip().lower() == "live"
            and self.is_configured()
        )
        return {
            "broker": "Upstox v2 (NSE/BSE)",
            "mode": "LIVE" if live else "STANDBY",
            "region": "IN",
            "configured": self.is_configured(),
            "active": live,
        }


class AlpacaBrokerAdapter(BrokerAdapter):
    """Alpaca Markets REST adapter for US equities."""

    name = "alpaca"
    region = "US"

    def is_configured(self) -> bool:
        return bool(
            os.getenv("ALPACA_API_KEY", "").strip()
            and os.getenv("ALPACA_SECRET_KEY", "").strip()
        )

    def status_summary(self) -> dict[str, Any]:
        live = (
            os.getenv("TRADING_MODE", "paper").strip().lower() == "live"
            and self.is_configured()
        )
        return {
            "broker": "Alpaca Markets (US)",
            "mode": "LIVE" if live else "STANDBY",
            "region": "US",
            "configured": self.is_configured(),
            "active": live,
        }


def list_broker_statuses() -> list[dict[str, Any]]:
    return [
        PaperBrokerAdapter().status_summary(),
        UpstoxBrokerAdapter().status_summary(),
        AlpacaBrokerAdapter().status_summary(),
    ]
