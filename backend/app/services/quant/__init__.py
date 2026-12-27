"""TradeAI Institutional Quantitative Finance Package (v4 Limit-Breaking Engine)."""

from app.services.quant.alpha_mining import (
    EvolutionaryAlphaMiner,
    compute_worldquant_and_qlib_alphas,
    evaluate_symbolic_alpha,
)
from app.services.quant.factors import (
    compute_barra_factor_decomposition,
    compute_rank_ic_diagnostics,
)

__all__ = [
    "EvolutionaryAlphaMiner",
    "compute_barra_factor_decomposition",
    "compute_rank_ic_diagnostics",
    "compute_worldquant_and_qlib_alphas",
    "evaluate_symbolic_alpha",
]
