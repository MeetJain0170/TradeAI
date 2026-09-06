from __future__ import annotations

from external.upstox_client import UpstoxClient


def test_option_chain_and_contract_paths(monkeypatch) -> None:
    client = UpstoxClient("test-token")
    calls = []

    def fake_get(path, params):
        calls.append((path, params))
        return {"status": "success", "data": [{"expiry": "2026-09-29"}]}

    monkeypatch.setattr(client, "_get", fake_get)

    assert client.get_option_contracts("NSE_EQ|INE002A01018", "2026-09-29")
    assert client.get_option_chain("NSE_EQ|INE002A01018", "2026-09-29")
    assert calls == [
        (
            "/option/contract",
            {"instrument_key": "NSE_EQ|INE002A01018", "expiry_date": "2026-09-29"},
        ),
        (
            "/option/chain",
            {"instrument_key": "NSE_EQ|INE002A01018", "expiry_date": "2026-09-29"},
        ),
    ]


def test_missing_token_fails_before_network() -> None:
    client = UpstoxClient(None)
    try:
        client.get_option_contracts("NSE_EQ|INE002A01018")
    except RuntimeError as exc:
        assert "not configured" in str(exc)
    else:
        raise AssertionError("Expected missing-token failure")


def test_previous_open_interest_uses_latest_completed_candle(monkeypatch) -> None:
    client = UpstoxClient("test-token")
    calls = []

    def fake_get_v3(path, params=None):
        calls.append((path, params))
        return {
            "status": "success",
            "data": {
                "candles": [
                    ["2026-09-01T00:00:00+05:30", 1, 1, 1, 1, 100, 42000],
                    ["2026-09-02T00:00:00+05:30", 1, 1, 1, 1, 100, 43500],
                ]
            },
        }

    monkeypatch.setattr(client, "_get_v3", fake_get_v3)

    assert client.get_previous_open_interest("NSE_FO|12345") == 43500
    assert calls
    assert "/historical-candle/NSE_FO%7C12345/days/1/" in calls[0][0]
