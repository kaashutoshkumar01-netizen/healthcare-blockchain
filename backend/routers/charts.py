"""Aggregate numbers for the charts. Counts and buckets only: no names, no records."""
from collections import Counter
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import Appointment, EmergencyAccessLog, ResearchAdmission, ResearchClaim, User
from routers.authentication import get_current_user

router = APIRouter()


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("$", "").strip())
    except (TypeError, ValueError):
        return None


def _hist(values, width, lo=None, hi=None):
    """Equal-width buckets as [{"label": "20-29", "count": n}]."""
    values = [v for v in values if v is not None]
    if not values:
        return []
    lo = min(values) if lo is None else lo
    hi = max(values) if hi is None else hi
    lo = (lo // width) * width
    n = int((hi - lo) // width) + 1
    c = Counter(min(int((v - lo) // width), n - 1) for v in values)
    if width >= 1000:       # 10000 -> "10k"
        lab = lambda i: f"{int((lo + i * width) // 1000)}-{int((lo + (i + 1) * width) // 1000)}k"
    else:
        lab = lambda i: f"{int(lo + i * width)}-{int(lo + (i + 1) * width - 1)}"
    return [{"label": lab(i), "count": c.get(i, 0)} for i in range(n)]


@router.get("/admin/charts")
def admin_charts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin account required")
    roles = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    appt = dict(db.query(Appointment.status, func.count(Appointment.id)).group_by(Appointment.status).all())
    emerg = dict(db.query(EmergencyAccessLog.status, func.count(EmergencyAccessLog.id)).group_by(EmergencyAccessLog.status).all())
    today = datetime.utcnow().date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    created = Counter(r[0].date() for r in db.query(Appointment.created_at).filter(Appointment.created_at >= datetime.combine(days[0], datetime.min.time())).all() if r[0])
    return {"users_by_role": roles, "appointments_by_status": appt, "emergency_by_status": emerg,
            "appointments_per_day": [{"label": d.strftime("%d %b"), "count": created.get(d, 0)} for d in days]}


@router.get("/research/charts")
def research_charts(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != "doctor":
        raise HTTPException(status_code=403, detail="Access denied: doctor role required")
    adm = db.query(ResearchAdmission.age, ResearchAdmission.gender, ResearchAdmission.medical_condition,
                   ResearchAdmission.admission_date, ResearchAdmission.billing_amount, ResearchAdmission.admission_type).all()
    claims = db.query(ResearchClaim.claim_status, ResearchClaim.billed_amount, ResearchClaim.insurance_type).all()
    per_year = Counter()
    for a in adm:
        if a.admission_date and len(a.admission_date) >= 7:
            per_year[a.admission_date[:7]] += 1
    months = sorted(per_year)
    return {
        "admissions_total": len(adm), "claims_total": len(claims),
        "condition": dict(Counter(a.medical_condition for a in adm if a.medical_condition).most_common(10)),
        "gender": dict(Counter(a.gender for a in adm if a.gender)),
        "admission_type": dict(Counter(a.admission_type for a in adm if a.admission_type)),
        "age_histogram": _hist([a.age for a in adm if a.age is not None], 10, 0),
        "billing_histogram": _hist([_num(a.billing_amount) for a in adm], 10000, 0),
        "admissions_per_month": [{"label": m, "count": per_year[m]} for m in months],
        "claim_status": dict(Counter(c.claim_status for c in claims if c.claim_status)),
        "claim_insurance_type": dict(Counter(c.insurance_type for c in claims if c.insurance_type)),
        "claim_billed_histogram": _hist([_num(c.billed_amount) for c in claims], 100, 0),
    }
