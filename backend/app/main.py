from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.repository import repo
from app.modules.access_management.router import router as access_management_router
from app.modules.administration.router import router as administration_router
from app.modules.alerts.router import router as alerts_router
from app.modules.assessments.router import router as assessments_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.interactions.router import router as interactions_router
from app.modules.medications.router import router as medications_router
from app.modules.notifications.router import router as notifications_router
from app.modules.patient_history.router import router as patient_history_router
from app.modules.patients.router import router as patients_router
from app.modules.professionals.router import router as professionals_router
from app.modules.questionnaires.router import router as questionnaires_router
from app.modules.schedules.router import router as schedules_router
from app.modules.treatments.router import router as treatments_router
from app.modules.users.router import router as users_router

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="Backend modular integrado ao Supabase Auth e PostgreSQL, com controle RBAC+ABAC e conformidade LGPD.",
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
    docs_url=f"{settings.API_V1_PREFIX}/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
async def healthcheck():
    return {"status": "ok", "service": "alento-backend", "phase": "fase-1-fundacao"}


@app.get("/health/integrations", tags=["health"], summary="Diagnostico de conexao com Supabase")
async def integration_health():
    supabase_status = "pending_credentials"
    if repo.is_supabase_active:
        try:
            repo.client.table("papeis").select("codigo").limit(1).execute()
            supabase_status = "connected"
        except Exception:
            supabase_status = "error"


    return {
        "supabase": {
            "url": settings.SUPABASE_URL or None,
            "status": supabase_status,
        },
    }


for module_router in (
    auth_router,
    users_router,
    patients_router,
    professionals_router,
    administration_router,
    access_management_router,
    medications_router,
    treatments_router,
    interactions_router,
    questionnaires_router,
    assessments_router,
    schedules_router,
    patient_history_router,
    alerts_router,
    notifications_router,
    audit_router,
):
    app.include_router(module_router, prefix=settings.API_V1_PREFIX)
