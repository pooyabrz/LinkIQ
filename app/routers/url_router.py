from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
import os
from app.services.url_service import URLService
from app.repositories.url_repository import URLRepository

router = APIRouter(prefix="/urls", tags=["urls"])

def get_db():
    engine = create_engine(os.getenv("DATABASE_URL"))
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_url_service(db: Session = Depends(get_db)):
    repo = URLRepository(db)
    return URLService(repo)

class URLRequest(BaseModel):
    original_url: str

@router.post("/", status_code=status.HTTP_201_CREATED)
def create_url(request: URLRequest, service: URLService = Depends(get_url_service)):
    try:
        return service.create_short_url(request.original_url)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"status": "failure", "message": str(ve)})
    except Exception:
        raise HTTPException(status_code=500, detail={"status": "failure", "message": "Internal error"})

@router.get("/", status_code=status.HTTP_200_OK)
def get_all_urls(service: URLService = Depends(get_url_service)):
    return service.get_all_urls()