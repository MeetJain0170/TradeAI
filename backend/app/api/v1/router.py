"""Main API v1 router aggregating all v1 sub-routers."""

from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.algo.router import router as algo_router
from app.api.v1.auth import router as auth_router
from app.api.v1.backtesting.router import router as backtesting_router
from app.api.v1.derivatives import router as derivatives_router
from app.api.v1.features import router as features_router
from app.api.v1.health import router as health_router
from app.api.v1.intelligence.router import router as intelligence_router
from app.api.v1.market_data.router import router as market_data_router
from app.api.v1.mlops.router import router as mlops_router
from app.api.v1.quant.router import router as quant_router
from app.api.v1.rag import router as rag_router
from app.api.v1.research.router import router as research_router
from app.api.v1.trading.router import router as trading_router

router = APIRouter()

router.include_router(auth_router, prefix="/v1")
router.include_router(health_router, prefix="/v1")
router.include_router(market_data_router, prefix="/v1")
router.include_router(features_router, prefix="/v1")
router.include_router(derivatives_router, prefix="/v1")
router.include_router(rag_router, prefix="/v1")
router.include_router(research_router, prefix="/v1")
router.include_router(agents_router, prefix="/v1")
router.include_router(trading_router, prefix="/v1")
router.include_router(algo_router, prefix="/v1")
router.include_router(intelligence_router, prefix="/v1")
router.include_router(backtesting_router, prefix="/v1")
router.include_router(mlops_router, prefix="/v1")
router.include_router(quant_router, prefix="/v1")
