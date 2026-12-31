from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from ..models import Cohort, Major, Subject
from ..schemas.management import CatalogInput, CatalogView, Collection, EntityId, SessionInput, SessionView
from ..security import RosterManager, require_admin
from ..services import academic as service
from ..services.accounts import require_teacher_classes
from ..services.demo import DEMO_COHORT_CODE, DEMO_MAJOR_CODE, DEMO_SUBJECT_CODE
from .management import Db, PositiveId


router = APIRouter(tags=["academic"])
admin_only = [Depends(require_admin)]
_DEMO_CATALOG_CODE = {Major: DEMO_MAJOR_CODE, Cohort: DEMO_COHORT_CODE, Subject: DEMO_SUBJECT_CODE}


def catalog_routes(path, model):
    catalog = APIRouter(prefix=path, tags=[model.__tablename__])

    @catalog.get("", response_model=Collection[CatalogView])
    def list_catalog(db: Db, actor: RosterManager):
        items = service.list_catalog(db, model)
        if getattr(actor, "is_demo", False):
            allowed_code = _DEMO_CATALOG_CODE.get(model)
            items = [item for item in items if item.code == allowed_code]
        return Collection[CatalogView](items=items, total=len(items))

    @catalog.post("", response_model=CatalogView, status_code=201, dependencies=admin_only)
    def create_catalog_item(body: CatalogInput, db: Db):
        return service.save_catalog(db, model, body)

    @catalog.put("/{entity_id}", response_model=CatalogView, dependencies=admin_only)
    def update_catalog_item(entity_id: PositiveId, body: CatalogInput, db: Db):
        return service.save_catalog(db, model, body, entity_id)

    @catalog.delete("/{entity_id}", status_code=204, dependencies=admin_only)
    def delete_catalog_item(entity_id: PositiveId, db: Db):
        service.delete_catalog(db, model, entity_id)
        return Response(status_code=204)

    return catalog


for table in (Major, Cohort, Subject):
    router.include_router(catalog_routes(f"/{table.__tablename__}", table))


class ClassSubjectInput(BaseModel):
    subject_id: EntityId


@router.get("/classes/{class_id}/subjects", response_model=Collection[CatalogView], dependencies=admin_only)
def list_class_subjects(class_id: PositiveId, db: Db, actor: RosterManager):
    require_teacher_classes(db, actor, [class_id])
    items = service.list_class_subjects(db, class_id)
    return Collection[CatalogView](items=items, total=len(items))


@router.post("/classes/{class_id}/subjects", response_model=CatalogView, status_code=201, dependencies=admin_only)
def add_class_subject(class_id: PositiveId, body: ClassSubjectInput, db: Db):
    return service.add_class_subject(db, class_id, body.subject_id)


@router.delete("/classes/{class_id}/subjects/{subject_id}", status_code=204, dependencies=admin_only)
def remove_class_subject(class_id: PositiveId, subject_id: PositiveId, db: Db):
    service.remove_class_subject(db, class_id, subject_id)
    return Response(status_code=204)


@router.get("/classes/{class_id}/subjects/{subject_id}/sessions", response_model=Collection[SessionView],
            dependencies=admin_only)
def list_sessions(class_id: PositiveId, subject_id: PositiveId, db: Db, actor: RosterManager):
    require_teacher_classes(db, actor, [class_id])
    items = service.list_sessions(db, class_id, subject_id)
    return Collection[SessionView](items=items, total=len(items))


@router.post("/classes/{class_id}/sessions", response_model=SessionView, status_code=201, dependencies=admin_only)
def create_session(class_id: PositiveId, body: SessionInput, db: Db):
    return service.save_session(db, class_id, body)


@router.put("/classes/{class_id}/sessions/{session_id}", response_model=SessionView, dependencies=admin_only)
def update_session(class_id: PositiveId, session_id: PositiveId, body: SessionInput, db: Db):
    return service.save_session(db, class_id, body, session_id)


@router.delete("/classes/{class_id}/sessions/{session_id}", status_code=204, dependencies=admin_only)
def delete_session(class_id: PositiveId, session_id: PositiveId, db: Db):
    service.delete_session(db, class_id, session_id)
    return Response(status_code=204)
