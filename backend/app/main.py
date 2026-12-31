import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT
from .migrations import migrate
from .database import SessionLocal, engine
from .routers import admin, auth, invoices, orders, reviews
from .seed import add_sample_users, add_benchmarks
from .services.worker import worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
DIST = ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    migrate(engine)
    with SessionLocal() as db:
        add_sample_users(db)
        add_benchmarks(db)
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="BillSahi API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
for module in (auth, invoices, orders, reviews, admin):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
async def readable_errors(_request: Request, error: RequestValidationError):
    first = error.errors()[0]
    name = str(first["loc"][-1]).replace("_", " ")
    return JSONResponse({"detail": f"{name}: {first['msg'].removeprefix('Value error, ')}"}, status_code=422)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    import json, time
    if request.method in {"POST","PATCH","PUT","DELETE"} and request.headers.get("sec-fetch-site")=="cross-site":
        return JSONResponse({"detail":"Cross-site request denied."},status_code=403)
    if request.url.path=="/api/invoices" and request.method=="POST":
        from .config import get_settings
        length=request.headers.get("content-length","")
        if not length.isdecimal() or len(length)>12:
            return JSONResponse({"detail":"Provide an upload content length."},status_code=411)
        if int(length)>(get_settings().max_upload_mb+1)*1024*1024:
            return JSONResponse({"detail":"Upload exceeds request limit."},status_code=413)
    started=time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        logging.getLogger("billsahi").error(json.dumps({"event":"request_failed","error_type":type(exc).__name__}))
        response = JSONResponse({"detail":"Request failed. Please retry or contact your administrator."},status_code=500)
    if request.url.path.startswith("/api/"):
        logging.getLogger("billsahi").info(json.dumps(dict(method=request.method,route=getattr(request.scope.get("route"),"path",None),
            status=response.status_code,ms=round((time.perf_counter()-started)*1000))))
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; font-src 'self' data:"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/api/health", tags=["Health"])
def health():
    return {"status": "ok"}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"], include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "This address does not exist.")


# The built web app is served from the same address as the API, so one command starts everything.
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str):
        file = (DIST / path).resolve()
        return FileResponse(file if path and file.is_relative_to(DIST.resolve()) and file.is_file() else DIST / "index.html")
