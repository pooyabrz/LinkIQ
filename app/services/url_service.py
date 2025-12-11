from datetime import datetime, timedelta
import os
from sqlalchemy.orm import Session
from app.repositories.url_repository import URLRepository
from app.utils.short_code import encode_base62
from app.models.url import URL
from pydantic import HttpUrl, validate_call

class URLService:
    def __init__(self, url_repo: URLRepository):
        self.url_repo = url_repo
        self.ttl_minutes = int(os.getenv("APP_TTL_MINUTES", 1440))

    @validate_call
    def create_short_url(self, original_url: HttpUrl) -> dict:
        try:
            url = self.url_repo.create_url(str(original_url))
            url.short_code = encode_base62(url.id)
            self.url_repo.session.commit()
            return {"status": "success", "data": {"short_code": url.short_code, "original_url": url.original_url, "created_at": url.created_at}}
        except Exception as e:
            raise ValueError(f"Error creating URL: {str(e)}")

    def get_all_urls(self) -> dict:
        urls = self.url_repo.get_all_urls()
        data = [{"short_code": u.short_code, "original_url": u.original_url, "created_at": u.created_at} for u in urls]
        return {"status": "success", "data": data}

    # Bonus: TTL cleanup command (call manually or via scheduler)
    def delete_expired_links(self):
        expiration_time = datetime.utcnow() - timedelta(minutes=self.ttl_minutes)
        stmt = select(URL).where(URL.created_at < expiration_time)
        expired = self.url_repo.session.scalars(stmt).all()
        for u in expired:
            self.url_repo.session.delete(u)
        self.url_repo.session.commit()
        return len(expired)