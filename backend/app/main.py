from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import require_permission
from app.api.routers import ai_decisions, analysis_workspace, announcements, auth, dashboard, exports, inventory, inventory_valuation, model_settings, rag, reports, reservations, roles, sales, sales_profit, text_to_sql, users
from app.core.config import settings
from app.core.performance import performance_middleware
from app.db.init_db import init_db
from app.api.routers import group_buy
from app.api.routers import group_buy_inbound
from app.api.routers import ocr
from app.api.routers import inventory_watches
from app.api.routers import annual_match
from app.api.routers import christmas, christmas_admin


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        openapi_url=f"{settings.API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "Server-Timing",
            "X-Request-ID",
            "X-Response-Time-Ms",
            "X-DB-Query-Count",
            "X-DB-Time-Ms",
            "X-DB-Slow-Query-Count",
            "X-ODS-Query-Count",
            "X-ODS-Time-Ms",
            "X-ADS-Query-Count",
            "X-ADS-Time-Ms",
            "X-BI-Query-Mode",
            "X-BI-Response-Source",
            "X-BI-Dual-Status",
            "Content-Disposition",
        ],
    )
    app.middleware("http")(performance_middleware)

    @app.get("/")
    def root() -> dict:
        return {
            "code": 0,
            "message": "ok",
            "data": {
                "name": settings.PROJECT_NAME,
                "docs": "/docs",
                "api_prefix": settings.API_PREFIX,
            },
        }

    app.include_router(auth.router, prefix=settings.API_PREFIX)
    app.include_router(annual_match.router, prefix=settings.API_PREFIX)
    app.include_router(christmas.router, prefix=settings.API_PREFIX)
    app.include_router(christmas_admin.router, prefix=settings.API_PREFIX)
    app.include_router(annual_match.public_router, prefix=settings.API_PREFIX)
    app.include_router(ocr.router, prefix=settings.API_PREFIX)
    app.include_router(inventory_watches.router, prefix=settings.API_PREFIX)
    app.include_router(group_buy.router, prefix=settings.API_PREFIX)
    app.include_router(group_buy_inbound.router, prefix=settings.API_PREFIX)
    app.include_router(dashboard.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("dashboard.view"))])
    app.include_router(inventory.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("inventory.view"))])
    app.include_router(inventory_valuation.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("inventory.view"))])
    app.include_router(reservations.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("inventory.view"))])
    app.include_router(reports.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("report.monthly.view"))])
    app.include_router(sales.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("sales.view"))])
    app.include_router(sales_profit.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("sales.profit.view"))])
    app.include_router(exports.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("data.export"))])
    app.include_router(text_to_sql.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("ai.text_to_sql.use"))])
    app.include_router(users.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("system.users.manage"))])
    app.include_router(roles.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("system.roles.manage"))])
    app.include_router(model_settings.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("system.models.manage"))])
    app.include_router(announcements.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("system.announcements.manage"))])
    app.include_router(ai_decisions.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("ai.decision.view"))])
    app.include_router(analysis_workspace.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("ai.decision.view"))])
    app.include_router(rag.router, prefix=settings.API_PREFIX, dependencies=[Depends(require_permission("ai.assistant.use"))])
    return app


app = create_app()
