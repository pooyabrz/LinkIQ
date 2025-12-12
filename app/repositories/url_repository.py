"""Repository for URL entity database operations."""

from typing import Optional
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from app.models.url import URL
from app.core.config import settings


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
    
    def get_by_short_code(self, short_code: str) -> Optional[URL]:
        """
        Retrieve a URL record by its short code.
        
        Args:
            short_code: The short code to search for
            
        Returns:
            URL: The URL object if found, None otherwise
        """
        return self.db.query(URL).filter(
            URL.short_code == short_code
        ).first()
    
    def get_all(self) -> list[URL]:
        """
        Retrieve all URL records from the database.
        
        Returns:
            list[URL]: List of all URL objects
        """
        return self.db.query(URL).all()
    
    def delete_by_short_code(self, short_code: str) -> bool:
        """
        Delete a URL record by its short code.
        
        Args:
            short_code: The short code of the record to delete
            
        Returns:
            bool: True if record was deleted, False if not found
        """
        url = self.db.query(URL).filter(
            URL.short_code == short_code
        ).first()
        
        if url:
            self.db.delete(url)
            self.db.commit()
            return True
        return False
    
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
    
    def delete_expired(self) -> int:
        """
        Delete all expired URLs based on TTL configuration.
        
        Expiration logic: created_at + APP_TTL_MINUTES < now()
        
        Returns:
            int: Number of URLs deleted
        """
        # Calculate expiration threshold
        ttl_minutes = settings.APP_TTL_MINUTES
        ttl_delta = timedelta(minutes=ttl_minutes)
        now = datetime.now(timezone.utc)
        expiration_threshold = now - ttl_delta
        
        # Find all URLs created before expiration threshold
        expired_urls = self.db.query(URL).filter(
            URL.created_at < expiration_threshold
        ).all()
        
        count = len(expired_urls)
        
        # Delete each expired URL
        for url in expired_urls:
            self.db.delete(url)
        
        # Commit changes
        if count > 0:
            self.db.commit()
        
        return count
    
    def get_expired(self) -> list[URL]:
        """
        Retrieve all expired URLs based on TTL configuration.
        
        Expiration logic: created_at + APP_TTL_MINUTES < now()
        
        Returns:
            list[URL]: List of expired URL objects
        """
        # Calculate expiration threshold
        ttl_minutes = settings.APP_TTL_MINUTES
        ttl_delta = timedelta(minutes=ttl_minutes)
        now = datetime.now(timezone.utc)
        expiration_threshold = now - ttl_delta
        
        # Find all URLs created before expiration threshold
        return self.db.query(URL).filter(
            URL.created_at < expiration_threshold
        ).all()
