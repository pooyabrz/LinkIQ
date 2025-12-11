import re
import string
import secrets
from typing import Optional
from app.repositories.url_repository import URLRepository


class URLValidator:
    """Validates URL format and content."""
    
    # Basic URL regex pattern
    URL_PATTERN = re.compile(
        r'^https?://'  # Protocol (http or https)
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+[A-Z]{2,6}\.?|'  # Domain
        r'localhost|'  # Localhost
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'  # IP address
        r'(?::\d+)?'  # Optional port
        r'(?:/?|[/?]\S+)$',
        re.IGNORECASE
    )
    
    @staticmethod
    def validate_url(url: str) -> tuple[bool, Optional[str]]:
        """
        Validate if the provided URL is in a valid format.
        
        Args:
            url: The URL to validate
            
        Returns:
            tuple[bool, Optional[str]]: (is_valid, error_message)
        """
        if not url:
            return False, "Original URL cannot be empty"
        
        if len(url) > 2048:
            return False, "URL exceeds maximum length of 2048 characters"
        
        if not URLValidator.URL_PATTERN.match(url):
            return False, "Invalid URL format. Must start with http:// or https://"
        
        return True, None


class ShortCodeGenerator:
    """Generates unique short codes for URLs."""
    
    # Base62 alphabet: a-z, A-Z, 0-9
    ALPHABET = string.ascii_lowercase + string.ascii_uppercase + string.digits
    DEFAULT_LENGTH = 6
    
    @staticmethod
    def generate_random_code(length: int = DEFAULT_LENGTH) -> str:
        """
        Generate a random Base62 short code.
        
        Args:
            length: Length of the short code (default 6)
            
        Returns:
            str: Random short code
        """
        return ''.join(secrets.choice(ShortCodeGenerator.ALPHABET) for _ in range(length))
    
    @staticmethod
    def int_to_base62(num: int, length: int = DEFAULT_LENGTH) -> str:
        """
        Convert an integer to Base62 string.
        
        Args:
            num: Integer to convert
            length: Minimum length of output
            
        Returns:
            str: Base62 encoded string
        """
        alphabet = ShortCodeGenerator.ALPHABET
        if num == 0:
            return alphabet[0].zfill(length)
        
        digits = []
        while num:
            digits.append(alphabet[num % 62])
            num //= 62
        
        code = ''.join(reversed(digits))
        return code.rjust(length, alphabet[0])


class URLService:
    """
    Service for URL shortening operations.
    Orchestrates repository access and business logic.
    Follows dependency injection pattern.
    """
    
    def __init__(self, repository: URLRepository):
        """
        Initialize service with repository dependency.
        
        Args:
            repository: URLRepository instance for data access
        """
        self.repository = repository
        self.validator = URLValidator()
        self.code_generator = ShortCodeGenerator()
    
    def create_short_url(self, original_url: str) -> tuple[dict, Optional[str]]:
        """
        Create a shortened URL with validation.
        
        Args:
            original_url: The original URL to shorten
            
        Returns:
            tuple[dict, Optional[str]]: (url_data, error_message)
                - On success: (url_dict, None)
                - On error: (empty_dict, error_message)
        """
        # Validate URL
        is_valid, error_msg = self.validator.validate_url(original_url)
        if not is_valid:
            return {}, error_msg
        
        # Generate unique short code
        short_code = self._generate_unique_short_code()
        
        # Save to database
        try:
            url_obj = self.repository.create(original_url, short_code)
            return {
                "id": url_obj.id,
                "original_url": url_obj.original_url,
                "short_code": url_obj.short_code,
                "created_at": url_obj.created_at.isoformat()
            }, None
        except Exception as e:
            return {}, f"Database error: {str(e)}"
    
    def get_original_url(self, short_code: str) -> Optional[str]:
        """
        Retrieve the original URL by short code.
        
        Args:
            short_code: The short code to look up
            
        Returns:
            Optional[str]: Original URL if found, None otherwise
        """
        url_obj = self.repository.get_by_short_code(short_code)
        return url_obj.original_url if url_obj else None
    
    def get_all_urls(self) -> list[dict]:
        """
        Get all shortened URLs.
        
        Returns:
            list[dict]: List of URL data dictionaries
        """
        urls = self.repository.get_all()
        return [
            {
                "id": url.id,
                "original_url": url.original_url,
                "short_code": url.short_code,
                "created_at": url.created_at.isoformat()
            }
            for url in urls
        ]
    
    def delete_url(self, short_code: str) -> tuple[bool, Optional[str]]:
        """
        Delete a shortened URL by short code.
        
        Args:
            short_code: The short code to delete
            
        Returns:
            tuple[bool, Optional[str]]: (success, error_message)
        """
        deleted = self.repository.delete_by_short_code(short_code)
        if deleted:
            return True, None
        return False, f"URL with short code '{short_code}' not found"
    
    def _generate_unique_short_code(self) -> str:
        """
        Generate a unique short code that doesn't exist in the database.
        
        Returns:
            str: Unique short code
        """
        max_attempts = 10
        for _ in range(max_attempts):
            code = self.code_generator.generate_random_code()
            if not self.repository.short_code_exists(code):
                return code
        
        raise RuntimeError("Failed to generate unique short code after maximum attempts")
