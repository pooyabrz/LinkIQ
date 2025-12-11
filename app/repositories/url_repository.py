from sqlalchemy import select, insert
from sqlalchemy.orm import Session
from app.models.url import URL

class URLRepository:
    def __init__(self, session: Session):
        self.session = session

    def create_url(self, original_url: str) -> URL:
        stmt = insert(URL).values(original_url=original_url, short_code="temp")  # Temp, update later
        result = self.session.execute(stmt)
        self.session.commit()
        return self.session.get(URL, result.inserted_primary_key[0])

    def get_all_urls(self) -> list[URL]:
        stmt = select(URL)
        return self.session.scalars(stmt).all()