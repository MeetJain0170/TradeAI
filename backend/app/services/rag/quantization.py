"""Stage 2 Scaling: Qdrant int8 Scalar Quantization (4x RAM reduction) & Tenant Filters."""

from __future__ import annotations

from typing import Any


def build_int8_quantization_config(*, quantile: float = 0.99, always_ram: bool = True) -> dict[str, Any]:
    """Return Qdrant ScalarQuantization config cutting 1024-dim BGE-M3 RAM usage by ~4x."""
    return {
        "scalar": {
            "type": "int8",
            "quantile": quantile,
            "always_ram": always_ram,
        }
    }


def build_tenant_filter(
    symbol: str,
    *,
    user_id: str | None = None,
    include_public: bool = True,
) -> dict[str, Any]:
    """Build a Qdrant payload filter isolating private user PDFs while allowing public filings."""
    must: list[dict[str, Any]] = [
        {"key": "symbol", "match": {"value": symbol.strip().upper()}},
    ]
    if user_id:
        if include_public:
            must.append(
                {
                    "should": [
                        {"key": "visibility", "match": {"value": "public"}},
                        {"key": "user_id", "match": {"value": str(user_id)}},
                    ]
                }
            )
        else:
            must.append({"key": "user_id", "match": {"value": str(user_id)}})
    elif include_public:
        must.append({"key": "visibility", "match": {"value": "public"}})
    return {"must": must}
