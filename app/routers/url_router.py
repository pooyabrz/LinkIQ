from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.repositories.url_repository import URLRepository
from app.services.url_service import URLService


# Pydantic request/response models
class CreateURLRequest(BaseModel):
    """Request model for creating a shortened URL."""
    original_url: str


class URLResponse(BaseModel):
    """Response model for URL data."""
    id: int
    original_url: str
    short_code: str
    created_at: str


class APIResponse(BaseModel):
    """Standard API response envelope."""
    status: str  # "success" or "failure"
    data: Optional[dict | list] = None
    message: Optional[str] = None


# Create router
router = APIRouter(prefix="/api/v1", tags=["urls"])


def get_url_service(db: Session = Depends(get_db)) -> URLService:
    """
    Dependency provider for URLService.
    Injects repository into service via constructor.
    
    Args:
        db: Database session
        
    Returns:
        URLService: Service instance with injected dependencies
    """
    repository = URLRepository(db)
    return URLService(repository)


@router.post(
    "/urls",
    response_model=APIResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a shortened URL",
    description="Accepts a URL and generates a unique short code for it"
)
async def create_short_url(
    request: CreateURLRequest,
    service: URLService = Depends(get_url_service)
) -> APIResponse:
    """
    Create a new shortened URL.
    
    Accepts JSON with original_url, validates it, generates unique short_code,
    and saves to database.
    
    Args:
        request: Request containing original_url
        service: Injected URLService dependency
        
    Returns:
        APIResponse: status=success with link info (HTTP 201)
        or status=failure with error (HTTP 400/500)
    """
    url_data, error = service.create_short_url(request.original_url)
    
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=APIResponse(
                status="failure",
                message=error
            ).model_dump()
        )
    
    return APIResponse(
        status="success",
        data=url_data
    )


@router.get(
    "/u/{short_code}",
    summary="Redirect to original URL",
    description="Redirect to the original URL associated with the short code. Returns 410 Gone if URL has expired."
)
async def redirect_to_original(
    short_code: str,
    service: URLService = Depends(get_url_service)
):
    """
    Redirect to the original URL.
    
    Searches database for short_code. If found and not expired, redirects with 302.
    If expired, returns 410 Gone.
    If not found, returns JSON error with 404.
    
    Args:
        short_code: The short code to look up
        service: Injected URLService dependency
        
    Returns:
        RedirectResponse: Redirect to original URL (HTTP 302)
        or APIResponse: Error response (HTTP 404 or 410)
    """
    original_url = service.get_original_url(short_code)
    
    # Check if URL was not found
    url_info = service.get_url_with_expiration_info(short_code)
    
    if url_info is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=APIResponse(
                status="failure",
                message=f"Short URL '{short_code}' not found"
            ).model_dump()
        )
    
    # Check if URL has expired
    if url_info["is_expired"]:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=APIResponse(
                status="failure",
                message=f"Short URL '{short_code}' has expired and is no longer available"
            ).model_dump()
        )
    
    # If we got here, URL exists and is not expired
    return RedirectResponse(url=original_url, status_code=status.HTTP_302_FOUND)


@router.get(
    "/urls",
    response_model=APIResponse,
    status_code=status.HTTP_200_OK,
    summary="Get all shortened URLs",
    description="Returns a list of all shortened URL records"
)
async def get_all_urls(
    service: URLService = Depends(get_url_service)
) -> APIResponse:
    """
    Get all shortened URLs.
    
    Returns list of all records with their metadata.
    
    Args:
        service: Injected URLService dependency
        
    Returns:
        APIResponse: status=success with data list (HTTP 200)
    """
    try:
        urls = service.get_all_urls()
        return APIResponse(
            status="success",
            data=urls
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=APIResponse(
                status="failure",
                message=f"Internal server error: {str(e)}"
            ).model_dump()
        )


@router.get(
    "/urls/{short_code}/info",
    response_model=APIResponse,
    status_code=status.HTTP_200_OK,
    summary="Get URL info with expiration details",
    description="Returns URL metadata including expiration status and TTL information"
)
async def get_url_info(
    short_code: str,
    service: URLService = Depends(get_url_service)
) -> APIResponse:
    """
    Get URL information with expiration details.
    
    Returns URL data including created_at, expires_at, is_expired status,
    and TTL configuration.
    
    Args:
        short_code: The short code to look up
        service: Injected URLService dependency
        
    Returns:
        APIResponse: status=success with URL info (HTTP 200)
        or status=failure (HTTP 404)
    """
    url_info = service.get_url_with_expiration_info(short_code)
    
    if url_info is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=APIResponse(
                status="failure",
                message=f"Short URL '{short_code}' not found"
            ).model_dump()
        )
    
    return APIResponse(
        status="success",
        data=url_info
    )


@router.delete(
    "/urls/{short_code}",
    response_model=APIResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a shortened URL",
    description="Deletes a shortened URL record by its short code"
)
async def delete_url(
    short_code: str,
    service: URLService = Depends(get_url_service)
) -> APIResponse:
    """
    Delete a shortened URL.
    
    Deletes record with given short_code. If deleted, returns success with 200.
    If missing, returns error with 404.
    
    Args:
        short_code: The short code of the record to delete
        service: Injected URLService dependency
        
    Returns:
        APIResponse: status=success (HTTP 200)
        or status=failure (HTTP 404)
    """
    success, error = service.delete_url(short_code)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=APIResponse(
                status="failure",
                message=error
            ).model_dump()
        )
    
    return APIResponse(
        status="success",
        message=f"URL with short code '{short_code}' deleted successfully"
    )
