"""Phase U3: WorldQuant 101 Formulaic Alphas, Qlib Alpha158 & AST-Regularized Evolutionary LLM AlphaAgent.

Implements:
1. Vectorized `(T x N)` closed-form formulaic alphas from Kakushadze (2016) *101 Formulaic Alphas*
   and Yang et al. (2020) *Microsoft Qlib Alpha158*.
2. Safe AST Symbolic Alpha Compiler (`evaluate_symbolic_alpha`) supporting cross-sectional & time-series
   operators (`rank`, `zscore`, `ts_mean`, `ts_std`, `ts_delta`, `ts_rank`, `ts_corr`, `ts_decay`, `abs`, `log`, `sign`)
   with zero `eval()` security risk.
3. `EvolutionaryAlphaMiner` implementing *AlphaAgent* (Tang et al., 2025) & *QuantaAlpha* (Han et al., AAAI 2026):
   - AST structural originality check (counteracting alpha crowding)
   - Complexity depth & node-count penalty (preventing curve-fitted formulas)
   - Trajectory mutation & crossover evolving top Rank-IC symbolic expressions.
"""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.services.quant.factors import compute_rank_ic_diagnostics


# --------------------------------------------------------------------------- #
# Vectorized Time-Series & Cross-Sectional Primitive Operators                #
# --------------------------------------------------------------------------- #

def cs_rank(df: pd.DataFrame) -> pd.DataFrame:
    return df.rank(axis=1, pct=True)


def cs_zscore(df: pd.DataFrame) -> pd.DataFrame:
    mu = df.mean(axis=1)
    sd = df.std(axis=1).replace(0.0, np.nan)
    return df.sub(mu, axis=0).div(sd, axis=0).fillna(0.0)


def ts_delta(df: pd.DataFrame, window: int = 1) -> pd.DataFrame:
    w = max(1, int(window))
    return df - df.shift(w)


def ts_mean(df: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    w = max(2, int(window))
    return df.rolling(w, min_periods=max(1, w // 2)).mean()


def ts_std(df: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    w = max(2, int(window))
    return df.rolling(w, min_periods=max(2, w // 2)).std().fillna(0.0)


def ts_rank(df: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    w = max(2, int(window))
    return df.rolling(w, min_periods=max(2, w // 2)).rank(pct=True).fillna(0.5)


def ts_corr(x: pd.DataFrame, y: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    w = max(3, int(window))
    out = pd.DataFrame(index=x.index, columns=x.columns, dtype=float)
    for col in x.columns:
        if col in y.columns:
            out[col] = x[col].rolling(w, min_periods=3).corr(y[col])
    return out.replace([np.inf, -np.inf], 0.0).fillna(0.0)


def ts_decay_linear(df: pd.DataFrame, window: int = 10) -> pd.DataFrame:
    w = max(2, int(window))
    # Pure vectorized weighted shifted sum (~100x faster than rolling().apply(lambda...))
    weights = np.arange(w, 0, -1, dtype=float)
    weights /= weights.sum()
    acc = df * weights[0]
    for lag in range(1, w):
        acc = acc + df.shift(lag) * weights[lag]
    return acc.bfill().fillna(0.0)


# --------------------------------------------------------------------------- #
# WorldQuant Alpha101 + Qlib Alpha158 Vectorized Suite                        #
# --------------------------------------------------------------------------- #

def compute_worldquant_and_qlib_alphas(
    open_df: pd.DataFrame,
    high_df: pd.DataFrame,
    low_df: pd.DataFrame,
    close_df: pd.DataFrame,
    volume_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Compute canonical WorldQuant 101 Formulaic Alphas + Qlib Alpha158 cross-sectional signals."""
    ret_df = close_df.pct_change().fillna(0.0)
    vwap_df = (high_df + low_df + close_df) / 3.0
    hl_range = (high_df - low_df).replace(0.0, np.nan)

    alphas: dict[str, pd.DataFrame] = {}

    # WorldQuant Alpha #101: (close - open) / ((high - low) + 0.001)
    alphas["wq_alpha_101"] = (close_df - open_df) / ((high_df - low_df) + 0.001)

    # WorldQuant Alpha #006: -1 * correlation(open, volume, 10)
    alphas["wq_alpha_006"] = -1.0 * ts_corr(open_df, volume_df, 10)

    # WorldQuant Alpha #012: sign(delta(volume, 1)) * (-1 * delta(close, 1))
    alphas["wq_alpha_012"] = np.sign(ts_delta(volume_df, 1)) * (-1.0 * ts_delta(close_df, 1))

    # WorldQuant Alpha #026: -1 * ts_max(corr(ts_rank(volume, 5), ts_rank(high, 5), 5), 3)
    corr_vh = ts_corr(ts_rank(volume_df, 5), ts_rank(high_df, 5), 5)
    alphas["wq_alpha_026"] = -1.0 * corr_vh.rolling(3, min_periods=1).max()

    # WorldQuant Alpha #041: sqrt(high * low) - vwap
    alphas["wq_alpha_041"] = np.sqrt((high_df * low_df).clip(lower=0.0)) - vwap_df

    # WorldQuant Alpha #054: -(low - close) * (open^5) / ((low - high) * (close^5)) -> log-stabilized ratio
    denom_54 = ((low_df - high_df).replace(0.0, -1e-4)) * (close_df.clip(lower=1e-4))
    alphas["wq_alpha_054"] = -1.0 * ((low_df - close_df) * open_df.clip(lower=1e-4)) / denom_54

    # Qlib Alpha158 Core Factors
    alphas["qlib_kmid"] = (close_df - open_df) / open_df.replace(0.0, np.nan)
    alphas["qlib_ksft"] = (2.0 * close_df - high_df - low_df) / open_df.replace(0.0, np.nan)
    alphas["qlib_klens"] = hl_range / open_df.replace(0.0, np.nan)
    alphas["qlib_roc20"] = close_df / close_df.shift(20).replace(0.0, np.nan) - 1.0
    alphas["qlib_ma20_gap"] = close_df / ts_mean(close_df, 20).replace(0.0, np.nan) - 1.0
    alphas["qlib_vol_std20"] = ts_std(ret_df, 20)
    alphas["qlib_vstd20"] = ts_std(volume_df, 20) / ts_mean(volume_df, 20).replace(0.0, np.nan)
    alphas["qlib_wvma20"] = ts_mean((ret_df.abs() * volume_df), 20) / ts_mean(volume_df, 20).replace(0.0, np.nan)

    return {k: v.replace([np.inf, -np.inf], 0.0).fillna(0.0) for k, v in alphas.items()}


# --------------------------------------------------------------------------- #
# Turing-Safe AST Symbolic Expression Compiler                                #
# --------------------------------------------------------------------------- #

_ALLOWED_FUNCS = {
    "rank": cs_rank,
    "zscore": cs_zscore,
    "ts_delta": ts_delta,
    "ts_mean": ts_mean,
    "ts_std": ts_std,
    "ts_rank": ts_rank,
    "ts_corr": ts_corr,
    "ts_decay": ts_decay_linear,
    "abs": lambda x: np.abs(x),
    "sign": lambda x: np.sign(x),
    "log": lambda x: np.log1p(np.abs(x)) * np.sign(x),
}


def _ast_stats(tree: ast.AST) -> tuple[int, int, set[str]]:
    """Return `(node_count, max_depth, structural_shingles)` for complexity & originality regularization."""
    shingles: set[str] = set()

    def _walk(node: ast.AST, depth: int) -> tuple[int, int]:
        count = 1
        max_d = depth
        label = type(node).__name__
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            label = f"Call:{node.func.id}"
        elif isinstance(node, ast.Name):
            label = f"Var:{node.id}"
        elif isinstance(node, ast.Constant):
            label = f"Const:{node.value}"
        elif isinstance(node, ast.BinOp):
            label = f"Op:{type(node.op).__name__}"
        shingles.add(f"{depth}:{label}")
        for child in ast.iter_child_nodes(node):
            c_cnt, c_d = _walk(child, depth + 1)
            count += c_cnt
            max_d = max(max_d, c_d)
        return count, max_d

    cnt, md = _walk(tree, 1)
    return cnt, md, shingles


def evaluate_symbolic_alpha(
    expression: str,
    variables: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Safely compile and evaluate a symbolic quantitative formula over `(T x N)` variable panels."""
    tree = ast.parse(expression.strip(), mode="eval")
    node_count, max_depth, shingles = _ast_stats(tree)

    def _eval_node(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in variables:
                raise ValueError(f"Unknown symbolic variable '{node.id}'. Allowed: {sorted(variables)}")
            return variables[node.id]
        if isinstance(node, ast.UnaryOp):
            val = _eval_node(node.operand)
            if isinstance(node.op, ast.USub):
                return -val
            if isinstance(node.op, ast.UAdd):
                return val
            raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
        if isinstance(node, ast.BinOp):
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                denom = right.replace(0.0, np.nan) if isinstance(right, pd.DataFrame) else (right or 1e-8)
                res = left / denom
                return res.fillna(0.0) if isinstance(res, pd.DataFrame) else res
            raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            if fname not in _ALLOWED_FUNCS:
                raise ValueError(f"Disallowed function '{fname}'. Allowed: {sorted(_ALLOWED_FUNCS)}")
            args = [_eval_node(a) for a in node.args]
            return _ALLOWED_FUNCS[fname](*args)
        raise ValueError(f"Disallowed AST syntax node: {type(node).__name__}")

    result = _eval_node(tree)
    if not isinstance(result, pd.DataFrame):
        sample_df = next(iter(variables.values()))
        result = pd.DataFrame(float(result), index=sample_df.index, columns=sample_df.columns)
    clean_df = result.replace([np.inf, -np.inf], 0.0).fillna(0.0)
    return clean_df, {
        "expression": expression.strip(),
        "ast_node_count": node_count,
        "ast_max_depth": max_depth,
        "shingles": shingles,
    }


# --------------------------------------------------------------------------- #
# AlphaAgent + QuantaAlpha Evolutionary Alpha Mining Engine                   #
# --------------------------------------------------------------------------- #

@dataclass(slots=True)
class CandidateAlpha:
    name: str
    hypothesis: str
    expression: str


DEFAULT_EVOLUTIONARY_SEEDS: list[CandidateAlpha] = [
    CandidateAlpha(
        name="vol_adjusted_momentum_20d",
        hypothesis="Risk-adjusted 20-day return trend penalizing high-volatility whipsaws",
        expression="rank(ts_mean(ret, 20) / (ts_std(ret, 20) + 0.001))",
    ),
    CandidateAlpha(
        name="volume_confirmed_dip_reversion",
        hypothesis="Short-term 5-day oversold pullback accompanied by declining selling volume",
        expression="rank(-ts_mean(ret, 5)) - 0.4 * rank(ts_corr(close, volume, 10))",
    ),
    CandidateAlpha(
        name="intrabar_accumulation_pressure",
        hypothesis="Persistent closing near intrabar highs weighted by linear decay",
        expression="rank(ts_decay((close - low) / (high - low + 0.001), 10))",
    ),
    CandidateAlpha(
        name="breakout_efficiency_ratio",
        hypothesis="Directional 15-day displacement relative to realized volatility and volume expansion",
        expression="zscore(ts_delta(close, 15) / (close * ts_std(ret, 15) + 0.001)) + 0.3 * zscore(ts_rank(volume, 15))",
    ),
    CandidateAlpha(
        name="smart_flow_divergence",
        hypothesis="Negative price-volume correlation during low volatility compression",
        expression="-1.0 * rank(ts_corr(ret, volume, 10)) * rank(-ts_std(ret, 15))",
    ),
]


class EvolutionaryAlphaMiner:
    """AST-regularized evolutionary symbolic alpha discovery (*AlphaAgent* 2025 + *QuantaAlpha* 2026)."""

    def __init__(
        self,
        *,
        max_ast_nodes: int = 48,
        max_ast_depth: int = 9,
        max_ast_similarity: float = 0.78,
        max_signal_corr: float = 0.72,
    ) -> None:
        self.max_ast_nodes = max_ast_nodes
        self.max_ast_depth = max_ast_depth
        self.max_ast_similarity = max_ast_similarity
        self.max_signal_corr = max_signal_corr

    def mine_and_evolve(
        self,
        variables: dict[str, pd.DataFrame],
        candidates: list[CandidateAlpha] | None = None,
        *,
        generations: int = 2,
    ) -> dict[str, Any]:
        """Evaluate seed formulas, mutate/crossover top trajectories, and enforce originality + complexity gates."""
        pool = list(candidates or DEFAULT_EVOLUTIONARY_SEEDS)
        rets = variables["ret"]

        accepted: list[dict[str, Any]] = []
        accepted_shingles: list[set[str]] = []
        accepted_panels: list[pd.DataFrame] = []
        rejected: list[dict[str, Any]] = []

        def _evaluate_batch(batch: list[CandidateAlpha], gen_idx: int) -> list[tuple[float, CandidateAlpha]]:
            survivors: list[tuple[float, CandidateAlpha]] = []
            for cand in batch:
                try:
                    sig_df, meta = evaluate_symbolic_alpha(cand.expression, variables)
                except Exception as exc:
                    rejected.append({"name": cand.name, "reason": f"compile_error: {exc}", "generation": gen_idx})
                    continue

                # Gate 1: Complexity Regularization
                if meta["ast_node_count"] > self.max_ast_nodes or meta["ast_max_depth"] > self.max_ast_depth:
                    rejected.append(
                        {
                            "name": cand.name,
                            "expression": cand.expression,
                            "reason": f"complexity_exceeded (nodes={meta['ast_node_count']}, depth={meta['ast_max_depth']})",
                            "generation": gen_idx,
                        }
                    )
                    continue

                # Gate 2: AST Structural Originality Check
                shingles: set[str] = meta["shingles"]
                max_sim = max(
                    (len(shingles & prev_s) / max(1, len(shingles | prev_s)) for prev_s in accepted_shingles),
                    default=0.0,
                )
                if max_sim > self.max_ast_similarity:
                    rejected.append(
                        {
                            "name": cand.name,
                            "expression": cand.expression,
                            "reason": f"ast_crowding_similarity ({max_sim:.2f} > {self.max_ast_similarity})",
                            "generation": gen_idx,
                        }
                    )
                    continue

                # Gate 3: Cross-Sectional Signal Correlation Redundancy Check
                flat_sig = sig_df.to_numpy().ravel()
                max_corr = 0.0
                for prev_df in accepted_panels:
                    prev_flat = prev_df.to_numpy().ravel()
                    if np.std(flat_sig) > 1e-9 and np.std(prev_flat) > 1e-9:
                        c_val = abs(float(np.corrcoef(flat_sig, prev_flat)[0, 1]))
                        if np.isfinite(c_val):
                            max_corr = max(max_corr, c_val)
                if max_corr > self.max_signal_corr:
                    rejected.append(
                        {
                            "name": cand.name,
                            "expression": cand.expression,
                            "reason": f"signal_return_crowding ({max_corr:.2f} > {self.max_signal_corr})",
                            "generation": gen_idx,
                        }
                    )
                    continue

                ic_diag = compute_rank_ic_diagnostics(sig_df, rets, horizons=(1, 5, 10))
                fitness = abs(ic_diag["primary_rank_ic"]) - 0.001 * max(0, meta["ast_node_count"] - 10)

                accepted_shingles.append(shingles)
                accepted_panels.append(sig_df)
                accepted.append(
                    {
                        "name": cand.name,
                        "hypothesis": cand.hypothesis,
                        "expression": cand.expression,
                        "generation": gen_idx,
                        "ast_nodes": meta["ast_node_count"],
                        "ast_depth": meta["ast_max_depth"],
                        "max_ast_similarity": round(max_sim, 3),
                        "max_peer_corr": round(max_corr, 3),
                        "rank_ic": ic_diag["primary_rank_ic"],
                        "ic_ir": ic_diag["primary_ic_ir"],
                        "t_stat": ic_diag["primary_t_stat"],
                        "daily_turnover": ic_diag["estimated_daily_turnover"],
                        "ic_decay": ic_diag["ic_decay_curve"],
                        "latest_cross_sectional_scores": {
                            col: round(float(val), 4) for col, val in sig_df.iloc[-1].items()
                        },
                    }
                )
                survivors.append((fitness, cand))
            survivors.sort(key=lambda x: x[0], reverse=True)
            return survivors

        top = _evaluate_batch(pool, gen_idx=0)

        # QuantaAlpha Trajectory Crossover & Window Mutation across generations
        for gen in range(1, generations + 1):
            if len(top) < 2:
                break
            evolved_batch: list[CandidateAlpha] = []
            parent_a = top[0][1]
            parent_b = top[1][1]
            # Crossover combination (bounded if sub-trees are compact)
            evolved_batch.append(
                CandidateAlpha(
                    name=f"quanta_crossover_g{gen}",
                    hypothesis=f"Synergistic blend of ({parent_a.name}) and ({parent_b.name})",
                    expression=f"0.6 * ({parent_a.expression}) + 0.4 * ({parent_b.expression})",
                )
            )
            # Window horizon mutation
            mutated_expr = re.sub(r"\b10\b", "15", parent_a.expression, count=1)
            if mutated_expr != parent_a.expression:
                evolved_batch.append(
                    CandidateAlpha(
                        name=f"quanta_mutated_g{gen}",
                        hypothesis=f"Horizon-stabilized trajectory mutation of {parent_a.name}",
                        expression=f"ts_decay({mutated_expr}, 5)",
                    )
                )
            new_survivors = _evaluate_batch(evolved_batch, gen_idx=gen)
            top = sorted([*top, *new_survivors], key=lambda x: x[0], reverse=True)[:4]

        accepted.sort(key=lambda d: abs(d["rank_ic"]), reverse=True)
        return {
            "accepted_count": len(accepted),
            "rejected_count": len(rejected),
            "accepted_alphas": accepted,
            "rejected_alphas": rejected,
        }


import re  # noqa: E402  (used in trajectory mutation)
