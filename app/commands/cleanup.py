"""Cleanup CLI commands for URL management."""

import logging
from datetime import datetime, timezone
from app.core.db import SessionLocal
from app.repositories.url_repository import URLRepository

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def cleanup_expired_urls() -> dict:
    """
    Cleanup expired URLs from the database.
    
    This function:
    1. Fetches TTL configuration from environment
    2. Finds all URLs where: created_at + TTL < now()
    3. Deletes expired URLs
    4. Logs and returns results
    
    Returns:
        dict: Result of cleanup operation with count and details
    """
    db = SessionLocal()
    try:
        repository = URLRepository(db)
        
        logger.info("Starting cleanup of expired URLs...")
        
        # Get expired URLs before deletion for logging
        expired_urls = repository.get_expired()
        expired_count = len(expired_urls)
        
        if expired_count > 0:
            logger.info(f"Found {expired_count} expired URL(s) to delete")
            
            # Log details of expired URLs
            for url in expired_urls:
                logger.debug(f"  - {url.short_code}: {url.original_url} (created: {url.created_at})")
        
        # Delete expired URLs
        deleted_count = repository.delete_expired()
        
        result = {
            "success": True,
            "deleted_count": deleted_count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": f"Successfully deleted {deleted_count} expired URL(s)"
        }
        
        logger.info(result["message"])
        return result
    
    except Exception as e:
        error_message = f"Error during cleanup: {str(e)}"
        logger.error(error_message, exc_info=True)
        return {
            "success": False,
            "deleted_count": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": error_message,
            "error": str(e)
        }
    
    finally:
        db.close()


def get_expired_urls_count() -> dict:
    """
    Get count of expired URLs without deleting them.
    
    Returns:
        dict: Count and details of expired URLs
    """
    db = SessionLocal()
    try:
        repository = URLRepository(db)
        
        expired_urls = repository.get_expired()
        count = len(expired_urls)
        
        return {
            "success": True,
            "expired_count": count,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "urls": [
                {
                    "id": url.id,
                    "short_code": url.short_code,
                    "created_at": url.created_at.isoformat(),
                    "original_url": url.original_url
                }
                for url in expired_urls
            ]
        }
    
    except Exception as e:
        error_message = f"Error getting expired URLs: {str(e)}"
        logger.error(error_message, exc_info=True)
        return {
            "success": False,
            "expired_count": 0,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": error_message,
            "error": str(e)
        }
    
    finally:
        db.close()


if __name__ == "__main__":
    # This allows the script to be run directly for manual cleanup
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "list":
        result = get_expired_urls_count()
    else:
        result = cleanup_expired_urls()
    
    print("\n" + "="*50)
    print("Cleanup Operation Result")
    print("="*50)
    for key, value in result.items():
        if key != "urls":  # Don't print full URLs list in summary
            print(f"{key}: {value}")
    print("="*50 + "\n")
