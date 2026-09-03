from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx


class UpstoxClient:
    """Small synchronous client for the Upstox v2 market-data APIs."""

    BASE_URL = "https://api.upstox.com/v2"
    V3_BASE_URL = "https://api.upstox.com/v3"

    def __init__(
        self,
        access_token: str | None,
        timeout: float = 15.0,
    ) -> None:
        self.access_token = access_token.strip() if access_token else None
        self.timeout = timeout

    def _require_token(self) -> str:
        if not self.access_token:
            raise RuntimeError("Upstox market data is not configured.")
        return self.access_token

    def _get(
        self,
        path: str,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        token = self._require_token()

        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }

        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(
                    f"{self.BASE_URL}{path}",
                    params=params,
                    headers=headers,
                )
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Unable to reach Upstox: {exc}"
            ) from exc

        if response.status_code >= 400:
            detail = response.text[:500]
            raise RuntimeError(
                f"Upstox returned HTTP {response.status_code}: {detail}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError(
                "Upstox returned invalid JSON."
            ) from exc

        if not isinstance(payload, dict):
            raise RuntimeError(
                "Upstox returned an unexpected response."
            )

        if payload.get("status") not in (None, "success"):
            raise RuntimeError(
                f"Upstox request failed: {payload}"
            )

        return payload

    def _get_v3(
        self,
        path: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        token = self._require_token()
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(
                    f"{self.V3_BASE_URL}{path}",
                    params=params or {},
                    headers=headers,
                )
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Unable to reach Upstox: {exc}"
            ) from exc
        if response.status_code >= 400:
            detail = response.text[:500]
            raise RuntimeError(
                f"Upstox returned HTTP {response.status_code}: {detail}"
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise RuntimeError("Upstox returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Upstox returned an unexpected response.")
        if payload.get("status") not in (None, "success"):
            raise RuntimeError(f"Upstox request failed: {payload}")
        return payload

    def get_previous_open_interest(
        self,
        instrument_key: str,
    ) -> int | None:
        """Return the latest completed-session OI for a futures contract.

        Upstox full market quotes expose current OI but do not reliably expose
        previous OI in the REST snapshot. Historical Candle V3 includes OI as
        the seventh candle field, so use the latest completed trading session
        as the previous-OI reference for futures positioning.
        """
        if not instrument_key:
            return None

        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        to_date = today - timedelta(days=1)
        from_date = to_date - timedelta(days=7)
        encoded_key = quote(str(instrument_key), safe="")

        payload = self._get_v3(
            f"/historical-candle/{encoded_key}/days/1/{to_date.isoformat()}/{from_date.isoformat()}"
        )
        data = payload.get("data") or {}
        candles = data.get("candles", []) if isinstance(data, dict) else []
        if not isinstance(candles, list):
            return None

        valid = [
            candle for candle in candles
            if isinstance(candle, list) and len(candle) >= 7
        ]
        if not valid:
            return None

        valid.sort(key=lambda candle: str(candle[0]))
        try:
            oi = valid[-1][6]
            return int(float(oi)) if oi is not None else None
        except (TypeError, ValueError, OverflowError):
            return None

    @staticmethod
    def _rows(
        payload: dict[str, Any],
    ) -> list[dict[str, Any]]:
        rows = payload.get("data", [])

        if not isinstance(rows, list):
            return []

        return [
            row
            for row in rows
            if isinstance(row, dict)
        ]

    def find_underlying(
        self,
        symbol: str,
    ) -> dict[str, Any]:
        underlying = (
            symbol
            .strip()
            .upper()
            .removesuffix(".NS")
        )

        if not underlying:
            raise RuntimeError(
                "A valid NSE symbol is required."
            )

        payload = self._get(
            "/instruments/search",
            {
                "query": underlying,
                "exchanges": "NSE",
                "segments": "EQ",
                "page_number": 1,
                "records": 30,
            },
        )

        rows = self._rows(payload)

        exact = [
            row
            for row in rows
            if (
                str(row.get("trading_symbol", "")).upper()
                == underlying
                and str(row.get("segment", "")).upper()
                == "NSE_EQ"
            )
        ]

        candidates = exact or rows[:1]

        if not candidates:
            raise RuntimeError(
                f"Upstox could not resolve {underlying}."
            )

        instrument = candidates[0]

        if not instrument.get("instrument_key"):
            raise RuntimeError(
                f"Upstox could not resolve {underlying}."
            )

        return instrument

    def get_option_contracts(
        self,
        underlying_key: str,
        expiry_date: str | None = None,
    ) -> list[dict[str, Any]]:
        if not underlying_key:
            raise RuntimeError(
                "A valid underlying instrument key is required."
            )

        params: dict[str, Any] = {
            "instrument_key": underlying_key,
        }

        if expiry_date:
            params["expiry_date"] = expiry_date

        return self._rows(
            self._get(
                "/option/contract",
                params,
            )
        )

    def get_option_chain(
        self,
        underlying_key: str,
        expiry: str,
    ) -> list[dict[str, Any]]:
        if not underlying_key:
            raise RuntimeError(
                "A valid underlying instrument key is required."
            )

        if not expiry:
            raise RuntimeError(
                "A valid option expiry is required."
            )

        return self._rows(
            self._get(
                "/option/chain",
                {
                    "instrument_key": underlying_key,
                    "expiry_date": expiry,
                },
            )
        )

    def get_quotes(
        self,
        instrument_keys: list[str],
    ) -> dict[str, Any]:
        keys = [
            str(key).strip()
            for key in instrument_keys
            if key and str(key).strip()
        ]

        if not keys:
            return {}

        payload = self._get(
            "/market-quote/quotes",
            {
                "instrument_key": ",".join(keys),
            },
        )

        data = payload.get("data", {})

        return data if isinstance(data, dict) else {}

    def get_futures(
        self,
        symbol: str,
    ) -> list[dict[str, Any]]:
        underlying = (
            symbol
            .strip()
            .upper()
            .removesuffix(".NS")
        )

        if not underlying:
            raise RuntimeError(
                "A valid NSE symbol is required."
            )

        payload = self._get(
            "/instruments/search",
            {
                "query": underlying,
                "exchanges": "NSE",
                "segments": "FO",
                "instrument_types": "FUT",
                "page_number": 1,
                "records": 30,
            },
        )

        rows = self._rows(payload)

        futures = [
            row
            for row in rows
            if (
                str(row.get("instrument_type", "")).upper()
                == "FUT"
                and str(
                    row.get("underlying_symbol", "")
                ).upper()
                == underlying
                and row.get("instrument_key")
            )
        ]

        futures.sort(
            key=lambda row: str(
                row.get("expiry", "9999-99-99")
            )
        )

        if not futures:
            return []

        quotes = self.get_quotes(
            [
                str(row["instrument_key"])
                for row in futures
            ]
        )

        for row in futures:
            key = str(row["instrument_key"])

            quote = (
                quotes.get(key)
                or quotes.get(key.replace("|", ":"))
                or quotes.get(key.replace(":", "|"))
                or next(
                    (
                        value
                        for value in quotes.values()
                        if (
                            isinstance(value, dict)
                            and str(
                                value.get(
                                    "instrument_token",
                                    "",
                                )
                            )
                            == key
                        )
                    ),
                    {},
                )
            )

            market_quote = quote if isinstance(quote, dict) else {}
            if not any(
                market_quote.get(field) is not None
                for field in ("prev_oi", "previous_open_interest", "poi")
            ):
                try:
                    previous_oi = self.get_previous_open_interest(key)
                except RuntimeError:
                    previous_oi = None
                if previous_oi is not None:
                    market_quote["prev_oi"] = previous_oi
            row["market_quote"] = market_quote

        return futures