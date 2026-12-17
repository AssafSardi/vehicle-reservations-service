from fastapi import APIRouter

from .dependencies import DatabaseDep

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: DatabaseDep):
    with db.transaction() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}
