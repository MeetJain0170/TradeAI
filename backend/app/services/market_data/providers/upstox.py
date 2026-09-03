from __future__ import annotations

import asyncio
import time
from datetime import UTC, date, datetime
from decimal import Decimal

from config.settings import get_settings
from external.upstox_client import UpstoxClient

from app.services.market_data.providers.base import BaseMarketDataProvider
from app.services.market_data.types import (
    ProviderHealth,
    RawFuture,
    RawIndex,
    RawOHLCV,
    RawOption,
    RawQuote,
)


class UpstoxDerivativesProvider(BaseMarketDataProvider):
    """Upstox market-data provider for NSE futures and options."""

    PROVIDER_NAME = "upstox"

    RELATIVE_EXPIRIES = {
        "current_week",
        "next_week",
        "far_week",
        "current_month",
        "next_month",
        "far_month",
    }

    def __init__(self, client: UpstoxClient | None = None) -> None:
        token = get_settings().UPSTOX_ACCESS_TOKEN
        self.client = client or UpstoxClient(
            token.get_secret_value() if token else None
        )

    @staticmethod
    def supports(symbol: str) -> bool:
        return symbol.strip().upper().endswith(".NS")

    async def initialize(self) -> None:
        return None

    async def shutdown(self) -> None:
        return None

    async def health_check(self) -> ProviderHealth:
        start = time.perf_counter()
        now = datetime.now(UTC)

        try:
            await asyncio.to_thread(
                self.client.find_underlying,
                "RELIANCE.NS",
            )

            return ProviderHealth(
                True,
                self.PROVIDER_NAME,
                round((time.perf_counter() - start) * 1000, 2),
                now,
            )
        except Exception as exc:
            return ProviderHealth(
                False,
                self.PROVIDER_NAME,
                round((time.perf_counter() - start) * 1000, 2),
                now,
                str(exc),
            )

    async def get_option_expiries(self, symbol: str) -> list[str]:
        underlying = await asyncio.to_thread(
            self.client.find_underlying,
            symbol,
        )

        if not underlying or not underlying.get("instrument_key"):
            return []

        instrument_key = str(underlying["instrument_key"])

        contracts = await asyncio.to_thread(
            self.client.get_option_contracts,
            instrument_key,
        )

        return sorted(
            {
                str(contract["expiry"])
                for contract in contracts
                if contract.get("expiry")
            }
        )

    @staticmethod
    def _resolve_relative_expiry(keyword: str, expiries: list[str]) -> str | None:
        """Resolve weekly/monthly expiry aliases against actual exchange expiries."""
        dates = sorted({date.fromisoformat(value) for value in expiries})
        if not dates:
            return None
        if keyword in {"current_week", "next_week", "far_week"}:
            index = {"current_week": 0, "next_week": 1, "far_week": 2}[keyword]
            return dates[index].isoformat() if index < len(dates) else None
        today = date.today()
        month_groups: list[list[date]] = []
        cursor = (today.year, today.month)
        for _ in range(3):
            group = [value for value in dates if (value.year, value.month) == cursor and value >= today]
            if group:
                month_groups.append(group)
            year, month = cursor
            cursor = (year + 1, 1) if month == 12 else (year, month + 1)
        index = {"current_month": 0, "next_month": 1, "far_month": 2}[keyword]
        return min(month_groups[index]).isoformat() if index < len(month_groups) else None

    async def get_options_chain(
        self,
        symbol: str,
        expiry: str | None = None,
    ) -> tuple[list[RawOption], str | None]:
        try:
            # ---------------------------------------------------------
            # 1. Resolve the underlying instrument
            # ---------------------------------------------------------
            underlying = await asyncio.to_thread(
                self.client.find_underlying,
                symbol,
            )

            if not underlying:
                return [], (
                    f"Unable to identify the underlying instrument for "
                    f"{symbol.upper().removesuffix('.NS')}."
                )

            instrument_key = underlying.get("instrument_key")

            if not instrument_key:
                return [], (
                    f"Unable to identify the underlying instrument for "
                    f"{symbol.upper().removesuffix('.NS')}."
                )

            instrument_key = str(instrument_key)

            # ---------------------------------------------------------
            # 2. Load option contracts
            # ---------------------------------------------------------
            contracts = await asyncio.to_thread(
                self.client.get_option_contracts,
                instrument_key,
            )

            # ---------------------------------------------------------
            # 3. Build available expiry list
            # ---------------------------------------------------------
            expiries = sorted(
                {
                    str(contract["expiry"])
                    for contract in contracts
                    if contract.get("expiry")
                }
            )

            if not expiries:
                return [], (
                    f"No option expiries are available for "
                    f"{symbol.upper().removesuffix('.NS')}."
                )

            # ---------------------------------------------------------
            # 4. Resolve requested expiry
            # ---------------------------------------------------------
            if expiry:
                if expiry in expiries:
                    selected_expiry = expiry
                elif expiry in self.RELATIVE_EXPIRIES:
                    selected_expiry = self._resolve_relative_expiry(expiry, expiries)
                    if selected_expiry is None:
                        return [], (
                            f"Expiry {expiry} is unavailable for "
                            f"{symbol.upper().removesuffix('.NS')}."
                        )
                else:
                    return [], (
                        f"Expiry {expiry} is unavailable for "
                        f"{symbol.upper().removesuffix('.NS')}."
                    )
            else:
                selected_expiry = expiries[0]

            # ---------------------------------------------------------
            # 5. Map derivative instrument keys to contract metadata
            # ---------------------------------------------------------
            contract_map = {
                str(contract.get("instrument_key")): contract
                for contract in contracts
                if contract.get("instrument_key")
            }

            # ---------------------------------------------------------
            # 6. Fetch selected option chain
            # ---------------------------------------------------------
            rows = await asyncio.to_thread(
                self.client.get_option_chain,
                instrument_key,
                selected_expiry,
            )

            options: list[RawOption] = []

            # ---------------------------------------------------------
            # 7. Normalize call + put contracts
            # ---------------------------------------------------------
            for row in rows:
                strike = row.get("strike_price")
                expiry_value = row.get("expiry")

                if strike is None or not expiry_value:
                    continue

                for option_type, key in (
                    ("call", "call_options"),
                    ("put", "put_options"),
                ):
                    leg = row.get(key)

                    if not isinstance(leg, dict):
                        continue

                    leg_instrument_key = leg.get("instrument_key")

                    if not leg_instrument_key:
                        continue

                    market_data = leg.get("market_data") or {}
                    greeks = leg.get("option_greeks") or {}

                    leg_instrument_key = str(leg_instrument_key)

                    contract = contract_map.get(
                        leg_instrument_key,
                        {},
                    )

                    try:
                        expiry_date = date.fromisoformat(
                            str(expiry_value)
                        )
                    except ValueError:
                        continue

                    options.append(
                        RawOption(
                            symbol=str(
                                contract.get("trading_symbol")
                                or leg.get("trading_symbol")
                                or leg_instrument_key
                            ),
                            expiry=expiry_date,
                            strike=Decimal(str(strike)),
                            option_type=option_type,
                            last_price=self._decimal(
                                market_data.get("ltp")
                            ),
                            volume=self._int(
                                market_data.get("volume")
                            ),
                            open_interest=self._int(
                                market_data.get("oi")
                            ),
                            provider=self.PROVIDER_NAME,
                            provider_symbol=leg_instrument_key,
                            delta=self._float(
                                greeks.get("delta")
                            ),
                            gamma=self._float(
                                greeks.get("gamma")
                            ),
                            theta=self._float(
                                greeks.get("theta")
                            ),
                            vega=self._float(
                                greeks.get("vega")
                            ),
                            iv=self._float(
                                greeks.get("iv")
                            ),
                            pop=self._float(
                                greeks.get("pop")
                            ),
                            bid_price=self._decimal(
                                market_data.get("bid_price")
                            ),
                            ask_price=self._decimal(
                                market_data.get("ask_price")
                            ),
                            previous_open_interest=self._int(
                                market_data.get("prev_oi")
                            ),
                            previous_close=self._decimal(
                                market_data.get("close_price")
                            ),
                            lot_size=self._int(
                                contract.get("lot_size")
                            ),
                        )
                    )

            if not options:
                return [], (
                    f"No option data is available for "
                    f"{symbol.upper().removesuffix('.NS')}."
                )

            return options, None

        except Exception as exc:
            return [], f"Unable to load options: {exc}"

    async def get_futures(
        self,
        symbol: str,
    ) -> tuple[list[RawFuture], str | None]:
        try:
            rows = await asyncio.to_thread(
                self.client.get_futures,
                symbol,
            )

            futures: list[RawFuture] = []

            for row in rows:
                try:
                    expiry = date.fromisoformat(
                        str(row["expiry"])
                    )
                except (KeyError, ValueError):
                    continue

                quote = row.get("market_quote") or {}
                ohlc = quote.get("ohlc") or {}

                instrument_key = row.get("instrument_key")

                if not instrument_key:
                    continue

                futures.append(
                    RawFuture(
                        symbol=str(
                            row.get("trading_symbol")
                            or instrument_key
                        ),
                        expiry=expiry,
                        last_price=self._decimal(
                            quote.get("last_price")
                        ),
                        previous_close=self._decimal(
                            ohlc.get("close")
                        ),
                        volume=self._int(
                            quote.get("volume")
                        ),
                        open_interest=self._int(
                            quote.get("oi")
                        ),
                        previous_open_interest=self._int(
                            quote.get("prev_oi")
                        ),
                        oi_day_high=self._int(
                            quote.get("oi_day_high")
                        ),
                        oi_day_low=self._int(
                            quote.get("oi_day_low")
                        ),
                        lot_size=self._int(
                            row.get("lot_size")
                        ),
                        tick_size=self._decimal(
                            row.get("tick_size")
                        ),
                        provider=self.PROVIDER_NAME,
                        provider_symbol=str(instrument_key),
                        underlying_symbol=str(
                            row.get("underlying_symbol")
                            or symbol.upper().removesuffix(".NS")
                        ),
                    )
                )

            if not futures:
                return [], (
                    f"No futures contracts are available for "
                    f"{symbol.upper().removesuffix('.NS')}."
                )

            return futures, None

        except Exception as exc:
            return [], f"Unable to load futures: {exc}"

    @staticmethod
    def _decimal(value: object) -> Decimal | None:
        try:
            return Decimal(str(value)) if value is not None else None
        except (TypeError, ValueError, ArithmeticError):
            return None

    @staticmethod
    def _int(value: object) -> int | None:
        try:
            return int(float(value)) if value is not None else None
        except (TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _float(value: object) -> float | None:
        try:
            return float(value) if value is not None else None
        except (TypeError, ValueError, OverflowError):
            return None

    async def get_quote(self, symbol: str) -> RawQuote:
        raise NotImplementedError

    async def get_history(
        self,
        symbol: str,
        period: str = "1mo",
        interval: str = "1d",
    ) -> list[RawOHLCV]:
        raise NotImplementedError

    async def get_indices(self) -> list[RawIndex]:
        raise NotImplementedError