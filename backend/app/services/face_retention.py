import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, select

from ..database import SessionLocal, begin_write
from ..models import FaceApproval, FaceProfile, FaceReview, FaceReviewEvent
from .face_review import event, now


def purge_expired():
    from .face_images import delete_registration
    with SessionLocal() as db:
        ids = list(db.scalars(select(FaceReview.student_id).where(FaceReview.photo_expires_at <= now())))
    for student_id in ids:
        with SessionLocal() as db:
            delete_registration(db, student_id, photos_only=True)
    with SessionLocal() as db:
        begin_write(db)
        for active in db.scalars(select(FaceApproval).where(FaceApproval.expires_at <= now())):
            row = db.get(FaceReview, active.student_id)
            if row and row.status == "active":
                row.status, row.reason = "draft", "Embedding hết hạn; cần đăng ký và duyệt lại."
                row.revision += 1
                db.execute(delete(FaceProfile).where(FaceProfile.student_id == active.student_id))
                event(db, row, None, "expiry", row.reason)
            db.delete(active)
        db.execute(delete(FaceReviewEvent).where(FaceReviewEvent.created_at < now()-timedelta(days=365)))
        from ..models import RemoteVisionAuditEvent, RemoteVisionPairing
        from .remote_vision import TERMINAL_STATES, expire_stale_pairings
        expire_stale_pairings(db)
        db.execute(
            delete(RemoteVisionPairing).where(
                RemoteVisionPairing.status.in_(tuple(TERMINAL_STATES)),
                RemoteVisionPairing.updated_at < now() - timedelta(days=30),
            )
        )
        db.execute(
            delete(RemoteVisionAuditEvent).where(
                RemoteVisionAuditEvent.created_at < now() - timedelta(days=90),
            )
        )
        db.commit()


async def retention_worker():
    import anyio
    while True:
        try:
            await anyio.to_thread.run_sync(purge_expired)
        except Exception:
            logging.getLogger(__name__).error("Biometric retention cleanup failed; administrator action is required.")
        await asyncio.sleep(3600)
