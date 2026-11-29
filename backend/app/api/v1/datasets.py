from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.infra.db import get_db
from app.models.entities import User
from app.schemas.datasets import DatasetDetailOut, DatasetPatchRequest, DatasetSummaryOut
from app.services.datasets import (
    get_owned_dataset_or_404,
    list_project_datasets,
    patch_dataset_mappings_and_review,
    to_dataset_detail_out,
)

router = APIRouter(tags=["datasets"])


@router.get("/projects/{project_id}/datasets", response_model=list[DatasetSummaryOut])
def list_datasets_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DatasetSummaryOut]:
    return list_project_datasets(db, project_id=project_id, owner_id=current_user.id)


@router.get("/datasets/{dataset_id}", response_model=DatasetDetailOut)
def get_dataset_endpoint(
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailOut:
    ds = get_owned_dataset_or_404(db, dataset_id=dataset_id, owner_id=current_user.id)
    return to_dataset_detail_out(db, ds)


@router.patch("/datasets/{dataset_id}/mappings", response_model=DatasetDetailOut)
def patch_dataset_mappings_endpoint(
    dataset_id: str,
    body: DatasetPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetDetailOut:
    return patch_dataset_mappings_and_review(
        db, dataset_id=dataset_id, owner_id=current_user.id, patch=body
    )
