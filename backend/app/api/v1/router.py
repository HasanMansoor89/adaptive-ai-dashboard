from fastapi import APIRouter

from app.api.v1 import auth, dashboards, datasets, email, exports, files, jobs, projects

api_v1_router = APIRouter()
api_v1_router.include_router(auth.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(files.router)
api_v1_router.include_router(datasets.router)
api_v1_router.include_router(dashboards.router)
api_v1_router.include_router(exports.router)
api_v1_router.include_router(email.router)
api_v1_router.include_router(jobs.router)
