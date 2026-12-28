from fastapi import APIRouter, Depends

from app.api.guard import authorize
from app.api.v1 import (
    admin,
    ai,
    auth,
    calculations,
    dashboard_templates,
    dashboards,
    data_sources,
    exports,
    health,
    organizations,
    projects,
    public,
    sharing,
    worksheets,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(public.router)  # token-addressed; the share link itself is the credential
api_router.include_router(auth.router)  # public: register / login (and /me, /users/search guard themselves)
_guarded = [Depends(authorize)]  # authenticate + authorise every request on these routers
for _r in (admin, projects, data_sources, worksheets, calculations, dashboards, dashboard_templates, ai, exports, sharing, organizations):
    api_router.include_router(_r.router, dependencies=_guarded)
