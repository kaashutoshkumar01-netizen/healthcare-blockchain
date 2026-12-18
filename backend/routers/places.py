"""Clinic location: a doctor may publish a clinic name, city and map point so patients can search and sort doctors by distance.
The patient's own location is NEVER sent here; distance is worked out in the patient's browser."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from access import role_required
from database import get_db
from models import ClinicLocation, User
from routers.authentication import get_current_user

router = APIRouter()


class ClinicIn(BaseModel):
    clinic_name: str = Field(default="", max_length=80)
    city: str = Field(default="", max_length=60)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)


def _out(r):
    return {"clinic_name": r.clinic_name, "city": r.city, "latitude": r.latitude, "longitude": r.longitude} if r else \
        {"clinic_name": "", "city": "", "latitude": None, "longitude": None}


@router.get("/my/clinic")
def my_clinic(db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    role_required(me, "doctor")
    return _out(db.get(ClinicLocation, me.id))


@router.put("/my/clinic")
def save_clinic(body: ClinicIn, db: Session = Depends(get_db), me: User = Depends(get_current_user)):
    role_required(me, "doctor")
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(status_code=422, detail="Give both latitude and longitude, or neither")
    row = db.get(ClinicLocation, me.id) or ClinicLocation(user_id=me.id)
    row.clinic_name, row.city = body.clinic_name.strip(), body.city.strip()
    row.latitude = None if body.latitude is None else round(body.latitude, 5)
    row.longitude = None if body.longitude is None else round(body.longitude, 5)
    db.add(row); db.commit()
    return _out(row)
