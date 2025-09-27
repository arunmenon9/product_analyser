"""API routes for the product analysis service."""

import time
import os
import tempfile
from typing import Dict, Any, Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks, UploadFile, File
from fastapi.responses import JSONResponse

from .models import (
    IngestionRequest, IngestionResponse, ComprehensiveAnalysis,
    CategoryDetails, CategorySearchResult, DatabaseStats, HealthCheck,
    AnalysisRequest, CategoryQuery, ErrorResponse
)
from ..core.engine import ProductAnalysisEngine
from ..utils.config import get_config
from ..utils.logger import get_logger
from ..utils.exceptions import (
    ProductAnalysisError, IngestionError, AnalysisError,
    CategoryNotFoundError, InsufficientDataError
)

# Initialize router and logger
router = APIRouter()
logger = get_logger("api")

# Global engine instance with thread safety
_engine: Optional[ProductAnalysisEngine] = None
_start_time = time.time()
_engine_lock = None

try:
    import threading
    _engine_lock = threading.Lock()
except ImportError:
    _engine_lock = None


def get_engine() -> ProductAnalysisEngine:
    """Dependency to get the analysis engine - thread-safe singleton."""
    global _engine

    if _engine is not None:
        return _engine

    # Thread-safe engine creation
    if _engine_lock:
        with _engine_lock:
            if _engine is None:
                _engine = ProductAnalysisEngine()
    else:
        # Fallback without threading
        if _engine is None:
            _engine = ProductAnalysisEngine()

    return _engine


def handle_exceptions(func):
    """Decorator to handle common exceptions and return appropriate HTTP responses."""
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except CategoryNotFoundError as e:
            logger.warning(f"Category not found: {e}")
            raise HTTPException(
                status_code=404,
                detail={
                    "error": str(e),
                    "error_type": "CategoryNotFoundError",
                    "available_categories": e.available_categories[:10] if e.available_categories else []
                }
            )
        except InsufficientDataError as e:
            logger.warning(f"Insufficient data: {e}")
            raise HTTPException(
                status_code=400,
                detail={
                    "error": str(e),
                    "error_type": "InsufficientDataError",
                    "required_minimum": e.required_minimum,
                    "actual_count": e.actual_count
                }
            )
        except IngestionError as e:
            logger.error(f"Ingestion error: {e}")
            raise HTTPException(
                status_code=400,
                detail={
                    "error": str(e),
                    "error_type": "IngestionError"
                }
            )
        except AnalysisError as e:
            logger.error(f"Analysis error: {e}")
            raise HTTPException(
                status_code=500,
                detail={
                    "error": str(e),
                    "error_type": "AnalysisError"
                }
            )
        except ProductAnalysisError as e:
            logger.error(f"Product analysis error: {e}")
            raise HTTPException(
                status_code=500,
                detail={
                    "error": str(e),
                    "error_type": "ProductAnalysisError"
                }
            )
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            raise HTTPException(
                status_code=500,
                detail={
                    "error": "Internal server error",
                    "error_type": "UnexpectedError"
                }
            )
    return wrapper


@router.get("/health", response_model=HealthCheck)
def health_check(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Health check endpoint."""
    try:
        # Test database connection
        stats = engine.get_database_stats()
        db_status = "healthy" if stats else "degraded"
    except Exception:
        db_status = "unhealthy"

    uptime = time.time() - _start_time

    return HealthCheck(
        status="healthy" if db_status != "unhealthy" else "unhealthy",
        timestamp=datetime.now(),
        version="2.0.0",
        database_status=db_status,
        uptime_seconds=uptime
    )


@router.post("/ingest", response_model=IngestionResponse)
async def ingest_data(
    file: UploadFile = File(..., description="CSV file to upload"),
    validate_schema: bool = Query(True, description="Whether to validate CSV schema"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    engine: ProductAnalysisEngine = Depends(get_engine)
):
    """Ingest data from uploaded CSV file."""
    try:
        logger.info(f"Starting data ingestion from uploaded file: {file.filename}")

        # Validate file type
        if not file.filename or not file.filename.lower().endswith('.csv'):
            raise HTTPException(
                status_code=400,
                detail="Only CSV files are supported. Please upload a .csv file."
            )

        # Create temporary file to save uploaded content
        temp_file_path = None
        try:
            # Create temporary file with .csv extension
            with tempfile.NamedTemporaryFile(mode='wb', suffix='.csv', delete=False) as temp_file:
                temp_file_path = temp_file.name

                # Read and save uploaded file content
                content = await file.read()
                temp_file.write(content)
                temp_file.flush()

            # Process the CSV file
            result = engine.ingest_data_from_csv(
                temp_file_path,
                validate_schema=validate_schema
            )

            # Schedule cache cleanup in background
            background_tasks.add_task(engine.cleanup_cache)

            # Also save the file to the data directory with original name
            data_dir = "/app/data"
            os.makedirs(data_dir, exist_ok=True)
            saved_file_path = os.path.join(data_dir, f"uploaded_{file.filename}")

            # Copy temp file to permanent location
            import shutil
            shutil.copy2(temp_file_path, saved_file_path)

            # Add file info to result
            result["uploaded_file"] = {
                "original_filename": file.filename,
                "saved_as": saved_file_path,
                "file_size": len(content)
            }

        finally:
            # Clean up temporary file
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.unlink(temp_file_path)
                except OSError:
                    logger.warning(f"Failed to cleanup temporary file: {temp_file_path}")

        return IngestionResponse(**result)

    except CategoryNotFoundError as e:
        logger.warning(f"Category not found: {e}")
        raise HTTPException(
            status_code=404,
            detail={
                "error": str(e),
                "error_type": "CategoryNotFoundError",
                "available_categories": e.available_categories[:10] if e.available_categories else []
            }
        )
    except InsufficientDataError as e:
        logger.warning(f"Insufficient data: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error": str(e),
                "error_type": "InsufficientDataError",
                "minimum_required": e.minimum_required,
                "current_count": e.current_count
            }
        )
    except (IngestionError, AnalysisError) as e:
        logger.error(f"Analysis error: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "error_type": type(e).__name__
            }
        )
    except ProductAnalysisError as e:
        logger.error(f"Product analysis error: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "error_type": "ProductAnalysisError"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during ingestion: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "An unexpected error occurred during data ingestion",
                "error_type": "UnexpectedError"
            }
        )


@router.post("/ingest-url", response_model=IngestionResponse)
def ingest_data_from_url(
    request: IngestionRequest,
    background_tasks: BackgroundTasks,
    engine: ProductAnalysisEngine = Depends(get_engine)
):
    """Ingest data from CSV URL."""
    logger.info(f"Starting data ingestion from URL: {request.source_path}")

    if request.source_type != "url":
        raise HTTPException(
            status_code=400,
            detail="This endpoint only accepts source_type='url'"
        )

    result = engine.ingest_data_from_url(
        request.source_path,
        force_download=request.force_download
    )

    # Schedule cache cleanup in background
    background_tasks.add_task(engine.cleanup_cache)

    return IngestionResponse(**result)


@router.post("/analyze", response_model=ComprehensiveAnalysis)
def run_analysis(
    cache_results: bool = Query(True, description="Whether to cache analysis results"),
    force_refresh: bool = Query(False, description="Force refresh even if cached results exist"),
    engine: ProductAnalysisEngine = Depends(get_engine)
):
    """Run comprehensive product analysis."""
    try:
        logger.info("Starting comprehensive analysis")

        # Check for cached results if not forcing refresh
        if not force_refresh:
            cached_results = engine.db_manager.get_cached_results('comprehensive_analysis')
            if cached_results:
                logger.info("Returning cached analysis results")
                return ComprehensiveAnalysis(**cached_results)

        # Run fresh analysis
        results = engine.run_analysis(cache_results=cache_results)
        return ComprehensiveAnalysis(**results)

    except CategoryNotFoundError as e:
        logger.warning(f"Category not found: {e}")
        raise HTTPException(
            status_code=404,
            detail={
                "error": str(e),
                "error_type": "CategoryNotFoundError",
                "available_categories": e.available_categories[:10] if e.available_categories else []
            }
        )
    except InsufficientDataError as e:
        logger.warning(f"Insufficient data: {e}")
        raise HTTPException(
            status_code=400,
            detail={
                "error": str(e),
                "error_type": "InsufficientDataError",
                "minimum_required": e.minimum_required,
                "current_count": e.current_count
            }
        )
    except (IngestionError, AnalysisError) as e:
        logger.error(f"Analysis error: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "error_type": type(e).__name__
            }
        )
    except ProductAnalysisError as e:
        logger.error(f"Product analysis error: {e}")
        raise HTTPException(
            status_code=500,
            detail={
                "error": str(e),
                "error_type": "ProductAnalysisError"
            }
        )
    except Exception as e:
        logger.error(f"Unexpected error during analysis: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail={
                "error": "An unexpected error occurred during analysis",
                "error_type": "UnexpectedError"
            }
        )


@router.get("/debug/data-summary")
def debug_data_summary(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Debug endpoint to see data summary."""
    try:
        # Get basic data info
        query = """
        SELECT
            COUNT(*) as total_rows,
            COUNT(DISTINCT category) as unique_categories,
            AVG(rating) as avg_rating,
            STDDEV_POP(rating) as rating_std,
            MIN(rating) as min_rating,
            MAX(rating) as max_rating
        FROM products
        """
        overview = engine.db_manager.fetch_one(query)

        # Get category breakdown
        cat_query = """
        SELECT
            category,
            COUNT(*) as count,
            AVG(rating) as avg_rating,
            STDDEV_POP(rating) as std_dev
        FROM products
        GROUP BY category
        ORDER BY count DESC
        LIMIT 10
        """
        categories = engine.db_manager.fetch_all(cat_query)

        # Convert results safely
        overview_dict = {}
        if overview:
            if hasattr(overview, '_asdict'):
                overview_dict = overview._asdict()
            elif hasattr(overview, 'keys'):
                overview_dict = {key: overview[key] for key in overview.keys()}
            else:
                # Assume it's a tuple with known column order
                overview_dict = {
                    'total_rows': overview[0] if len(overview) > 0 else 0,
                    'unique_categories': overview[1] if len(overview) > 1 else 0,
                    'avg_rating': overview[2] if len(overview) > 2 else 0,
                    'rating_std': overview[3] if len(overview) > 3 else 0,
                    'min_rating': overview[4] if len(overview) > 4 else 0,
                    'max_rating': overview[5] if len(overview) > 5 else 0,
                }

        categories_list = []
        if categories:
            for row in categories:
                if hasattr(row, '_asdict'):
                    categories_list.append(row._asdict())
                elif hasattr(row, 'keys'):
                    categories_list.append({key: row[key] for key in row.keys()})
                else:
                    # Assume tuple format
                    categories_list.append({
                        'category': row[0] if len(row) > 0 else '',
                        'count': row[1] if len(row) > 1 else 0,
                        'avg_rating': row[2] if len(row) > 2 else 0,
                        'std_dev': row[3] if len(row) > 3 else 0,
                    })

        return {
            "overview": overview_dict,
            "top_categories": categories_list
        }
    except Exception as e:
        return {"error": str(e)}


@router.get("/analysis", response_model=ComprehensiveAnalysis)
def get_analysis(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get the latest analysis results."""
    # Try to get cached results first
    cached_results = engine.db_manager.get_cached_results('comprehensive_analysis')
    if cached_results:
        return ComprehensiveAnalysis(**cached_results)

    # If no cached results, run fresh analysis
    results = engine.run_analysis()
    return ComprehensiveAnalysis(**results)


@router.get("/categories/{category_name}", response_model=CategoryDetails)
def get_category_details(
    category_name: str,
    engine: ProductAnalysisEngine = Depends(get_engine)
):
    """Get detailed information about a specific category."""
    logger.info(f"Getting details for category: {category_name}")

    details = engine.get_category_details(category_name)
    if details is None:
        raise CategoryNotFoundError(category_name)

    return CategoryDetails(**details)


@router.get("/categories/search", response_model=list[CategorySearchResult])
def search_categories(
    q: str = Query(..., description="Search query"),
    limit: int = Query(10, ge=1, le=100, description="Maximum number of results"),
    engine: ProductAnalysisEngine = Depends(get_engine)
):
    """Search categories by name."""
    logger.info(f"Searching categories with query: {q}")

    results = engine.search_categories(q, limit)
    return [CategorySearchResult(**result) for result in results]


@router.get("/stats", response_model=DatabaseStats)
def get_database_stats(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get database statistics."""
    stats = engine.get_database_stats()
    return DatabaseStats(**stats)


@router.get("/overview")
def get_dataset_overview(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get dataset overview statistics."""
    overview = engine.statistics.get_dataset_overview()
    return overview


@router.get("/categories")
def get_category_statistics(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get category statistics."""
    # Try cached results first
    cached_results = engine.db_manager.get_cached_results('category_statistics')
    if cached_results:
        return cached_results

    # Calculate fresh if not cached
    stats = engine.statistics.calculate_category_statistics()
    return stats


@router.get("/variability")
def get_variability_analysis(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get rating variability analysis."""
    # Try cached results first
    cached_results = engine.db_manager.get_cached_results('variability_analysis')
    if cached_results:
        return cached_results

    # Calculate fresh if not cached
    analysis = engine.statistics.analyze_rating_variability()
    return analysis


@router.get("/significance")
def get_significance_analysis(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Get statistical significance analysis."""
    # Try cached results first
    cached_results = engine.db_manager.get_cached_results('significance_analysis')
    if cached_results:
        return cached_results

    # Calculate fresh if not cached
    analysis = engine.statistics.statistical_significance_analysis()
    return analysis


@router.post("/cache/clear")
def clear_cache(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Clear analysis cache."""
    logger.info("Clearing analysis cache")
    engine.cleanup_cache()
    return {"message": "Cache cleared successfully"}


@router.delete("/data")
def clear_data(engine: ProductAnalysisEngine = Depends(get_engine)):
    """Clear all product data."""
    logger.warning("Clearing all product data")
    engine.db_manager.clear_products()
    return {"message": "All product data cleared successfully"}


# Exception handlers are moved to main.py since APIRouter doesn't support exception_handler decorator