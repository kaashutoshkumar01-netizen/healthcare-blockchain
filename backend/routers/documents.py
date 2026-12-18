import uuid
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
import documents
from database import get_db
from models import PatientDocument
from routers.authentication import get_current_user
from access import my_patient, has_consent, ROLE_PURPOSES

router = APIRouter(tags=["Patient Documents"])

def meta(d):
    return {"id": d.id, "patient_id": d.patient_id, "filename": d.filename,
            "content_type": d.content_type, "size": d.size, "sha256": d.sha256, "created_at": d.created_at}

def store(file, patient_id, user, db):
    ct = file.content_type or ""
    if ct not in documents.TYPES:
        raise HTTPException(415, "Unsupported file type")
    data = file.file.read(documents.MAX_SIZE + 1)
    if not data or len(data) > documents.MAX_SIZE:
        raise HTTPException(413, "Maximum file size is 5 MB")
    try:
        documents.validate_content(data, ct)
    except documents.DocumentError as exc:
        raise HTTPException(415, str(exc))
    name = uuid.uuid4().hex
    saved = False
    try:
        digest = documents.save(data, name)
        saved = True
        d = PatientDocument(patient_id=patient_id, uploader_id=user.id,
            filename=(file.filename or "document")[:120], content_type=ct,
            size=len(data), sha256=digest, stored_name=name)
        db.add(d)
        db.commit()
        db.refresh(d)
        return meta(d)
    except Exception:
        db.rollback()
        if saved:
            try:
                documents.delete(name)
            except documents.DocumentError:
                pass
        raise HTTPException(500, "Document storage failed")

@router.post("/my/documents")
def upload_mine(file: UploadFile = File(...), user=Depends(get_current_user),
                db: Session = Depends(get_db)):
    return store(file, my_patient(db, user).patient_id, user, db)

@router.get("/my/documents")
def list_mine(user=Depends(get_current_user), db: Session = Depends(get_db)):
    pid = my_patient(db, user).patient_id
    return [meta(d) for d in db.query(PatientDocument).filter_by(patient_id=pid).all()]

@router.post("/documents/patient/{patient_id}")
def upload_patient(patient_id: int, file: UploadFile = File(...),
                   user=Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "doctor" or not has_consent(db, patient_id, user.id, scope='documents', purposes=ROLE_PURPOSES['doctor']):
        raise HTTPException(403, "Valid doctor consent required")
    return store(file, patient_id, user, db)

@router.get("/documents/patient/{patient_id}")
def list_patient(patient_id: int, user=Depends(get_current_user),
                 db: Session = Depends(get_db)):
    own = user.role == "patient" and my_patient(db, user).patient_id == patient_id
    doctor = user.role == "doctor" and has_consent(db, patient_id, user.id, scope='documents', purposes=ROLE_PURPOSES['doctor'])
    if not (own or doctor):
        raise HTTPException(403, "Access denied")
    return [meta(d) for d in db.query(PatientDocument).filter_by(patient_id=patient_id).all()]

@router.get("/documents/{document_id}")
def download(document_id: int, user=Depends(get_current_user),
             db: Session = Depends(get_db)):
    d = db.query(PatientDocument).filter_by(id=document_id).first()
    if not d:
        raise HTTPException(404, "Document not found")
    own = user.role == "patient" and my_patient(db, user).patient_id == d.patient_id
    doctor = user.role == "doctor" and has_consent(db, d.patient_id, user.id, scope='documents', purposes=ROLE_PURPOSES['doctor'])
    if not (own or doctor):
        raise HTTPException(403, "Access denied")
    try:
        data = documents.load(d.stored_name, d.sha256)
    except Exception:
        raise HTTPException(500, "Document integrity/storage error")
    return Response(data, media_type=d.content_type,
        headers={"Content-Disposition": f'attachment; filename="{d.filename}"'})
