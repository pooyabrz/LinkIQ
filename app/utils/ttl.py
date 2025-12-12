"""TTL (Time-To-Live) utilities for URL expiration management."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.orm import Session

from app.core.config import settings


class TTLManager:
    """Manages TTL (Time-To-Live) operations for URLs."""
    
    @staticmethod
    def is_expired(created_at: datetime) -> bool:
        """
        Check if a URL has expired based on its creation time and configured TTL.
        
        Args:
            created_at: The datetime when the URL was created
            
        Returns:
            bool: True if expired (created_at + TTL < now()), False otherwise
        """
        if created_at is None:
            return False
        
        # Ensure created_at is timezone-aware
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        
        # Calculate expiration time: created_at + TTL minutes
        ttl_delta = timedelta(minutes=settings.APP_TTL_MINUTES)
        expiration_time = created_at + ttl_delta
        
        # Get current time in UTC
        now = datetime.now(timezone.utc)
        
        # Return True if current time is past expiration time
        return now > expiration_time
    
    @staticmethod
    def get_expiration_time(created_at: datetime) -> datetime:
        """
        Calculate the expiration time for a URL.
        
        Args:
            created_at: The datetime when the URL was created
            
        Returns:
            datetime: The expiration datetime
        """
        if created_at is None:
            return None
        
        # Ensure created_at is timezone-aware
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        
        # Calculate expiration time: created_at + TTL minutes
        ttl_delta = timedelta(minutes=settings.APP_TTL_MINUTES)
        return created_at + ttl_delta
    
    @staticmethod
    def get_ttl_minutes() -> int:
        """
        Get configured TTL in minutes.
        
        Returns:
            int: TTL in minutes
        """
        return settings.APP_TTL_MINUTES
    
    @staticmethod
    def time_remaining(created_at: datetime) -> timedelta:
        """
        Calculate remaining time before URL expires.
        
        Args:
            created_at: The datetime when the URL was created
            
        Returns:
            timedelta: Time remaining (negative if expired)
        """
        if created_at is None:
            return None
        
        # Ensure created_at is timezone-aware
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        
        expiration_time = TTLManager.get_expiration_time(created_at)
        now = datetime.now(timezone.utc)
        
        return expiration_time - now
