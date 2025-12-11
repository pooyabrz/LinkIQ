from typing import Optional
from sqlalchemy.orm import Session
from app.models.url import URL


class URLRepository:
    """
    Repository for URL entity database operations.
    Implements CRUD operations following the Repository pattern.
    """
    
    def __init__(self, db: Session):
        """
        Initialize repository with database session.
        
        Args:
            db: SQLAlchemy session
        """
        self.db = db
    
    def create(self, original_url: str, short_code: str) -> URL:
        """
        Create a new URL record in the database.
        
        Args:
            original_url: The original long URL
            short_code: Generated unique short code
            
        Returns:
            URL: The created URL object
        """
        url = URL(original_url=original_url, short_code=short_code)
        self.db.add(url)
        self.db.commit()
        self.db.refresh(url)
        return url
    
    def get_all(self) -> list[URL]:
        """
        Retrieve all URL records from the database.
        
        Returns:
            list[URL]: List of all URL objects
        """
        return self.db.query(URL).all()
    
    def short_code_exists(self, short_code: str) -> bool:
        """
        Check if a short code already exists in the database.
        
        Args:
            short_code: The short code to check
            
        Returns:
            bool: True if exists, False otherwise
        """
        return self.db.query(URL).filter(
            URL.short_code == short_code
        ).first() is not None
