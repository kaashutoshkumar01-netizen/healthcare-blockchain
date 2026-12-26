from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel, Field

from database import engine
from models import Base

from routers import patient
from routers import doctor
from routers import consent
from routers import emergency, travel, demo
from routers import authentication
from routers import research
from routers import admin
from routers import services
from routers import compliance
from routers import appointments
from routers import charts
from routers import places
from routers import network
from routers import fabric_status
from routers import fabric_ops
from routers import fabric_proof
from routers import documents as documents_router
from routers import fhir as fhir_router
from routers import hardhat_dash

Base.metadata.create_all(bind=engine)

import os as _os0
# APP_ENV=production switches the interactive docs off (they list every route) and enables the HTTPS rules below.
_PROD = _os0.environ.get("APP_ENV", "").lower() == "production"
app = FastAPI(
    title="Healthcare Blockchain System",
    docs_url=None if _PROD else "/docs", redoc_url=None if _PROD else "/redoc", openapi_url=None if _PROD else "/openapi.json",
)

import os as _os
from fastapi.middleware.cors import CORSMiddleware

# Only needed when the frontend runs on a different origin (e.g. python -m http.server 3000).
# Example: export CORS_ORIGINS="http://localhost:3000"
_origins = [o.strip() for o in _os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"])

app.include_router(patient.router)

app.include_router(doctor.router)

app.include_router(consent.router)

app.include_router(emergency.router)
app.include_router(travel.router)
app.include_router(demo.router)

app.include_router(authentication.router)

app.include_router(research.router)

app.include_router(admin.router)

app.include_router(services.router)

app.include_router(compliance.router)
app.include_router(appointments.router)
app.include_router(charts.router)
app.include_router(places.router)
app.include_router(network.router)
app.include_router(fabric_status.router)
app.include_router(fabric_ops.router)
app.include_router(fabric_proof.router)
app.include_router(documents_router.router)
from routers import hospital_transfer
app.include_router(hospital_transfer.router)
app.include_router(fhir_router.router)
app.include_router(hardhat_dash.router)
import onchain
app.include_router(onchain.router)
import assistant
app.include_router(assistant.router)
import server_registry
app.include_router(server_registry.router)
server_registry.start()

import ledger_bridge


@app.get("/healthz")
def healthz():
    """For load balancers and Docker: answers ok if the database and the ledger can be read. No details are given."""
    from sqlalchemy import text
    from database import SessionLocal
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        ledger_bridge.status()
    except Exception:
        raise HTTPException(status_code=503, detail="Not ready")
    return {"status": "ok"}



@app.get("/ipfs/health")
def ipfs_health(_admin=Depends(admin.admin_only)):
    """Check the actual local IPFS HTTP API."""
    import urllib.request
    import urllib.error
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:5001/api/v0/version",
            data=b"",
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=3) as response:
            import json
            data = json.loads(response.read().decode())
        return {"status": "healthy", "ipfs_version": data.get("Version", "available")}
    except Exception:
        raise HTTPException(status_code=503, detail="IPFS API unavailable")

@app.get("/ledger/blocks")
def ledger_blocks(limit: int = 20):
    return ledger_bridge.blocks(max(1, min(limit, 100)))


@app.get("/ledger/merkle")
def ledger_merkle():
    """One hash that summarises every block (Merkle root). No patient data."""
    return ledger_bridge.merkle()


@app.get("/ledger/proof/{index}")
def ledger_proof_for(index: int):
    """Proof that block `index` is inside the Merkle root: the block hash plus about log2(n) sibling hashes."""
    if index < 0 or index >= ledger_bridge.merkle()["blocks"]:
        raise HTTPException(status_code=404, detail="No such block")
    return ledger_bridge.proof(index)


class ProofIn(BaseModel):
    block_hash: str = Field(min_length=64, max_length=64)
    root: str = Field(min_length=64, max_length=64)
    path: list[dict] = Field(max_length=64)


@app.post("/ledger/verify-proof")
def ledger_verify_proof(body: ProofIn):
    import ledger_proof
    return {"valid": ledger_proof.verify_proof(body.block_hash, body.path, body.root)}


@app.get("/ledger/public-key")
def ledger_public_key():
    """The public key that verifies block signatures and anchors."""
    return ledger_bridge.public_key()


@app.get("/ledger/anchor")
def ledger_anchor():
    """A fresh signed statement of the current chain head. Save it somewhere the server cannot reach."""
    return ledger_bridge.anchor_now(store=False)


@app.get("/ledger/anchor-at/{height}")
def ledger_anchor_at(height: int):
    """Return a signed checkpoint for a historical chain height."""
    if height < 0:
        raise HTTPException(status_code=400, detail="Invalid anchor height")
    try:
        return ledger_bridge.anchor_at(height)
    except ValueError:
        raise HTTPException(status_code=404, detail="Anchor height not found")



class AnchorIn(BaseModel):
    height: int = Field(ge=0)
    head_hash: str = Field(min_length=64, max_length=64)
    merkle_root: str = Field(min_length=64, max_length=64)
    created_at: float
    key_id: str = Field(max_length=32)
    signature: str = Field(max_length=200)


@app.post("/ledger/verify-anchor")
def ledger_verify_anchor(body: AnchorIn):
    return ledger_bridge.check_anchor(body.model_dump())


@app.get("/ledger/status")
def ledger_status():
    """Counts and integrity only; no patient data."""
    return ledger_bridge.status()


import os
from fastapi.staticfiles import StaticFiles

_FRONTEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend")
if os.path.isdir(_FRONTEND):
    # Same origin as the API, so no CORS is needed. Open http://localhost:8001/app/
    app.mount("/app", StaticFiles(directory=_FRONTEND, html=True), name="app")


from fastapi.responses import FileResponse, RedirectResponse, JSONResponse

@app.get("/fabric-dashboard", include_in_schema=False)
def fabric_dashboard():
    return FileResponse(os.path.join(_FRONTEND, "fabric-dashboard.html"))

from starlette.exceptions import HTTPException as _StarletteHTTPException


@app.exception_handler(_StarletteHTTPException)
async def _http_exc(request, exc):
    """Custom 404 page for browsers asking for a page; the API keeps returning JSON."""
    page = os.path.join(_FRONTEND, "404.html")
    wants_html = "text/html" in request.headers.get("accept", "") and request.url.path.startswith("/app")
    if exc.status_code == 404 and wants_html and os.path.isfile(page):
        return FileResponse(page, status_code=404)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


MAX_BODY = 1_000_000   # bytes; nothing in this app needs a bigger request, except document uploads (below)
MAX_MEDICAL_BODY = 2_000_000   # one base64 JPEG (browser shrinks it to 1280 px) for /assistant/medical-image
MAX_UPLOAD_BODY = 5_600_000   # 5 MB file plus the multipart wrapper; only the two upload routes may be this large


@app.middleware("http")
async def limit_body_and_https(request, call_next):
    """Reject oversized bodies (413). With FORCE_HTTPS=1 redirect plain http to https (behind a proxy that sets X-Forwarded-Proto)."""
    try:
        up = request.method == "POST" and (request.url.path == "/my/documents" or request.url.path.startswith("/documents/patient/"))
        limit = MAX_UPLOAD_BODY if up else (MAX_MEDICAL_BODY if request.url.path == "/assistant/medical-image" else MAX_BODY)
        if int(request.headers.get("content-length", "0")) > limit:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
    except ValueError:
        return JSONResponse({"detail": "Bad Content-Length"}, status_code=400)
    if _os.environ.get("FORCE_HTTPS") == "1" and request.headers.get("x-forwarded-proto", "https") != "https":
        return RedirectResponse(str(request.url.replace(scheme="https")), status_code=301)
    resp = await call_next(request)
    if _os.environ.get("FORCE_HTTPS") == "1":
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


import guards
app.middleware("http")(guards.guard_middleware)

@app.middleware("http")
async def security_headers(request, call_next):
    """Browser-side hardening for the web pages (the interactive API docs at /docs load their own assets, so they are left alone)."""
    resp = await call_next(request)
    resp.headers.setdefault("X-Served-By", server_registry.SERVER_ID)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/app"):
        extra = " ".join(_origins)           # separate-frontend mode talks to another origin
        resp.headers.setdefault("Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; "
            f"connect-src 'self' {extra}; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=(self)")
    return resp


@app.get("/robots.txt", include_in_schema=False)
def robots():
    return FileResponse(os.path.join(_FRONTEND, "robots.txt"), media_type="text/plain")


@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    return FileResponse(os.path.join(_FRONTEND, "sitemap.xml"), media_type="application/xml")


@app.get("/welcome", include_in_schema=False)
def welcome_redirect():
    return RedirectResponse("/app/welcome.html", status_code=301)     # permanent redirect


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/landing-app.html", status_code=302)


# Additive live Fabric dashboard integration
from routers import fabric_dash
app.include_router(fabric_dash.router)
app.include_router(fabric_dash.page_router)
from routers import fabric_dataset
app.include_router(fabric_dataset.router)
from routers import fabric_portal
app.include_router(fabric_portal.router)


@app.get("/ledger/stats", dependencies=[Depends(authentication.get_current_user)])
def live_ledger_stats():
    return ledger_bridge.stats()


@app.get("/ledger/block/{index}", dependencies=[Depends(authentication.get_current_user)])
def live_ledger_block(index: int):
    item = ledger_bridge.block_detail(index)
    if item is None:
        raise HTTPException(status_code=404, detail="Block not found")
    return item

