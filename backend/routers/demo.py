"""Demo login list. Exists only when DEMO_LOGIN=1 and never in production. Lists accounts made with --shared-password --demo-list.
This publishes a working password on purpose: use it for a classroom demo server with synthetic data, never for anything else."""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import DemoAccount, User

router = APIRouter(tags=["Demo"])


def _on():
    return os.environ.get("DEMO_LOGIN") == "1" and os.environ.get("APP_ENV", "").lower() != "production"


@router.get("/demo/accounts")
def demo_accounts(db: Session = Depends(get_db)):
    if not _on():
        raise HTTPException(status_code=404, detail="Not found")
    pw = os.environ.get("DEMO_PASSWORD", "")
    out = [{"username": u.username, "role": u.role, "label": d.label, "source": d.source}
           for d, u in db.query(DemoAccount, User).filter(DemoAccount.user_id == User.id).order_by(User.role, User.id).limit(200)]
    return {"password": pw, "accounts": out}
