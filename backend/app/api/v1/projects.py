from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_storage
from app.infra.db import get_db
from app.infra.storage import StorageAdapter
from app.models.entities import User
from app.schemas.projects import ProjectCreateRequest, ProjectOut, ProjectUpdateRequest
from app.services.projects import (
    create_project,
    delete_project,
    get_project_detail,
    list_projects,
    update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    body: ProjectCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return create_project(db, owner_id=current_user.id, data=body)


@router.get("", response_model=list[ProjectOut])
def list_projects_endpoint(
    include_archived: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    return list_projects(db, owner_id=current_user.id, include_archived=include_archived)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return get_project_detail(db, project_id=project_id, owner_id=current_user.id)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project_endpoint(
    project_id: str,
    body: ProjectUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return update_project(db, project_id=project_id, owner_id=current_user.id, data=body)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
) -> None:
    delete_project(db, project_id=project_id, owner_id=current_user.id, storage=storage)
