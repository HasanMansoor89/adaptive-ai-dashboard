from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.infra.storage import StorageAdapter
from app.models.entities import (
    Dashboard,
    Dataset,
    EmailDelivery,
    ExportRecord,
    ExtractionRun,
    JobRecord,
    Project,
    SourceFile,
)
from app.schemas.projects import ProjectCreateRequest, ProjectOut, ProjectUpdateRequest
from app.services.audit import record_audit_event


def _to_project_out(project: Project, file_count: int) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        owner_id=project.owner_id,
        name=project.name,
        description=project.description,
        reporting_context=project.reporting_context,
        is_archived=project.is_archived,
        file_count=file_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def create_project(db: Session, *, owner_id: str, data: ProjectCreateRequest) -> ProjectOut:
    name = data.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name cannot be blank.",
        )

    project = Project(
        id=str(uuid4()),
        owner_id=owner_id,
        name=name,
        description=data.description.strip() if data.description else None,
        reporting_context=data.reporting_context,
    )
    db.add(project)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="project.create",
        object_type="project",
        object_id=project.id,
        metadata={"reporting_context": project.reporting_context},
    )
    db.commit()
    db.refresh(project)
    return _to_project_out(project, 0)


def list_projects(
    db: Session, *, owner_id: str, include_archived: bool = False
) -> list[ProjectOut]:
    stmt = (
        select(Project, func.count(SourceFile.id))
        .outerjoin(SourceFile, SourceFile.project_id == Project.id)
        .where(Project.owner_id == owner_id)
        .group_by(Project.id)
        .order_by(Project.updated_at.desc())
    )
    if not include_archived:
        stmt = stmt.where(Project.is_archived.is_(False))
    rows = db.execute(stmt).all()
    return [_to_project_out(project, int(count)) for project, count in rows]


def get_owned_project_or_404(db: Session, *, project_id: str, owner_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    if project.owner_id != owner_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this project.",
        )
    return project


def get_project_detail(db: Session, *, project_id: str, owner_id: str) -> ProjectOut:
    project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    count = db.scalar(select(func.count(SourceFile.id)).where(SourceFile.project_id == project.id))
    return _to_project_out(project, int(count or 0))


def update_project(
    db: Session, *, project_id: str, owner_id: str, data: ProjectUpdateRequest
) -> ProjectOut:
    project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)

    if data.name is not None:
        cleaned = data.name.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Project name cannot be blank.",
            )
        project.name = cleaned
    if data.description is not None:
        project.description = data.description.strip() or None
    if data.reporting_context is not None:
        project.reporting_context = data.reporting_context
    if data.is_archived is not None:
        project.is_archived = data.is_archived

    project.updated_at = utc_now()
    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="project.update",
        object_type="project",
        object_id=project.id,
        metadata={"is_archived": project.is_archived},
    )
    db.commit()
    db.refresh(project)
    return get_project_detail(db, project_id=project.id, owner_id=owner_id)


def delete_project(db: Session, *, project_id: str, owner_id: str, storage: StorageAdapter) -> None:
    """Permanently delete an owned project, its DB metadata, and private stored files."""
    project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    project_name = project.name

    file_keys = list(
        db.scalars(select(SourceFile.storage_key).where(SourceFile.project_id == project.id)).all()
    )
    export_keys = list(
        db.scalars(
            select(ExportRecord.storage_key).where(ExportRecord.project_id == project.id)
        ).all()
    )

    db.execute(delete(EmailDelivery).where(EmailDelivery.project_id == project.id))
    db.execute(delete(ExportRecord).where(ExportRecord.project_id == project.id))
    db.execute(delete(Dashboard).where(Dashboard.project_id == project.id))
    db.execute(delete(JobRecord).where(JobRecord.project_id == project.id))

    for ds in db.scalars(select(Dataset).where(Dataset.project_id == project.id)).all():
        db.delete(ds)
    db.flush()

    db.execute(delete(ExtractionRun).where(ExtractionRun.project_id == project.id))
    db.execute(delete(SourceFile).where(SourceFile.project_id == project.id))
    db.delete(project)

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="project.delete",
        object_type="project",
        object_id=project_id,
        metadata={"project_name": project_name},
    )
    db.commit()

    for key in [*file_keys, *export_keys]:
        try:
            storage.delete(key)
        except Exception:
            pass
