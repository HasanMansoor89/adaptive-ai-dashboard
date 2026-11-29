from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.infra.db import get_db
from app.models.entities import User
from app.schemas.dashboards import (
    DashboardGenerateRequest,
    DashboardPatchRequest,
    DashboardQueryRequest,
    DashboardViewOut,
)
from app.services.dashboard import (
    generate_project_dashboard,
    get_latest_project_dashboard,
    patch_dashboard,
    query_dashboard,
)

router = APIRouter(tags=["dashboards"])


@router.post(
    "/projects/{project_id}/dashboard/generate",
    response_model=DashboardViewOut,
    status_code=status.HTTP_201_CREATED,
)
def generate_dashboard_endpoint(
    project_id: str,
    body: DashboardGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardViewOut:
    return generate_project_dashboard(
        db, project_id=project_id, owner_id=current_user.id, request=body
    )


@router.get("/projects/{project_id}/dashboard", response_model=DashboardViewOut | None)
def get_project_dashboard_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardViewOut | None:
    return get_latest_project_dashboard(db, project_id=project_id, owner_id=current_user.id)


@router.post("/dashboards/{dashboard_id}/query", response_model=DashboardViewOut)
def query_dashboard_endpoint(
    dashboard_id: str,
    body: DashboardQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardViewOut:
    return query_dashboard(db, dashboard_id=dashboard_id, owner_id=current_user.id, query=body)


@router.patch("/dashboards/{dashboard_id}", response_model=DashboardViewOut)
def patch_dashboard_endpoint(
    dashboard_id: str,
    body: DashboardPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardViewOut:
    return patch_dashboard(db, dashboard_id=dashboard_id, owner_id=current_user.id, patch=body)
