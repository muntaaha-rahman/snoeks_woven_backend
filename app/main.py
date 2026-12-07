from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auth import require_user
from app.config import settings
from app.database import Base, engine
from app.routers import auth, photos, uploads, visits

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Snoeks Wonen - Measurement App API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
for router in (visits.router, photos.router, uploads.router):
    app.include_router(router, dependencies=[Depends(require_user)])


@app.get("/health")
def health():
    return {"status": "ok"}
