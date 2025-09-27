"""Main application entry point."""

import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
import time
from datetime import datetime

from .api.routes import router
from .utils.config import get_config
from .utils.logger import setup_logging, get_logger


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    config = get_config()

    # Setup logging
    setup_logging()
    logger = get_logger("main")

    # Create FastAPI app
    app = FastAPI(
        title="Product Analysis Service",
        description="DuckDB-powered product analysis and statistical insights API",
        version="2.0.0",
        docs_url="/docs" if config.api.debug else None,
        redoc_url="/redoc" if config.api.debug else None,
    )

    # Add middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.api.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Request timing middleware
    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        process_time = time.time() - start_time
        response.headers["X-Process-Time"] = str(process_time)
        return response

    # Request logging middleware
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start_time = time.time()

        # Log request
        logger.info(f"Request: {request.method} {request.url}")

        response = await call_next(request)

        # Log response
        process_time = time.time() - start_time
        logger.info(
            f"Response: {response.status_code} - {process_time:.3f}s - "
            f"{request.method} {request.url.path}"
        )

        return response

    # Specific exception handlers
    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError):
        logger.warning(f"ValueError: {exc}")
        return JSONResponse(
            status_code=400,
            content={
                "error": str(exc),
                "error_type": "ValidationError",
                "timestamp": datetime.now().isoformat(),
                "path": str(request.url.path)
            }
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        logger.warning(f"HTTPException: {exc.status_code} - {exc.detail}")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.detail,
                "error_type": "HTTPError",
                "timestamp": datetime.now().isoformat(),
                "path": str(request.url.path)
            }
        )

    # Global exception handler (catch-all)
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "error": "Internal server error",
                "error_type": "UnexpectedError",
                "timestamp": datetime.now().isoformat(),
                "path": str(request.url.path)
            }
        )

    # Add routes
    app.include_router(router, prefix="/api/v1", tags=["analysis"])

    # Root endpoint
    @app.get("/")
    async def root():
        """Root endpoint with API information."""
        return {
            "name": "Product Analysis Service",
            "version": "2.0.0",
            "description": "DuckDB-powered product analysis and statistical insights",
            "docs_url": "/docs" if config.api.debug else "Documentation not available",
            "api_prefix": "/api/v1",
            "timestamp": datetime.now().isoformat()
        }

    # Health check endpoint (for Docker health checks)
    @app.get("/health")
    async def health():
        """Simple health check endpoint."""
        return {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "service": "Product Analysis Service",
            "version": "2.0.0"
        }

    # Custom OpenAPI schema
    def custom_openapi():
        if app.openapi_schema:
            return app.openapi_schema

        openapi_schema = get_openapi(
            title="Product Analysis Service API",
            version="2.0.0",
            description="""
            ## Product Analysis Service

            A powerful API for analyzing product ratings and categories using DuckDB for high-performance analytics.

            ### Features
            - **Data Ingestion**: Load product data from CSV files or URLs
            - **Statistical Analysis**: Calculate category performance metrics and rating variability
            - **Significance Testing**: Identify statistically significant high/low performers
            - **Caching**: Intelligent caching for performance optimization
            - **Search**: Find and explore product categories

            ### Getting Started
            1. **Ingest Data**: POST to `/api/v1/ingest` with your CSV file or URL
            2. **Run Analysis**: POST to `/api/v1/analyze` to generate insights
            3. **Explore Results**: Use GET endpoints to explore the analysis results

            ### Data Requirements
            Your CSV must contain at minimum:
            - A rating column (names like: `rating`, `stars`, `score`)
            - A category column (names like: `category`, `department`)

            The system automatically detects and maps various column naming conventions.
            """,
            routes=app.routes,
        )

        # Add custom info
        openapi_schema["info"]["x-logo"] = {
            "url": "https://fastapi.tiangolo.com/img/logo-margin/logo-teal.png"
        }

        app.openapi_schema = openapi_schema
        return app.openapi_schema

    app.openapi = custom_openapi

    logger.info("FastAPI application created successfully")
    return app


# Create the app instance
app = create_app()


def main():
    """Run the application."""
    config = get_config()

    # Configure uvicorn
    uvicorn_config = {
        "host": config.api.host,
        "port": config.api.port,
        "log_level": "info",
        "access_log": True,
    }

    # Add development-specific settings
    if config.environment == "development":
        uvicorn_config.update({
            "reload": True,
            "reload_dirs": ["src"],
        })

    # Add production-specific settings
    elif config.environment == "production":
        uvicorn_config.update({
            "workers": 4,
            "loop": "uvloop",
            "http": "httptools",
        })

    print(f"Starting Product Analysis Service on {config.api.host}:{config.api.port}")
    print(f"Environment: {config.environment}")
    print(f"API Documentation: http://{config.api.host}:{config.api.port}/docs")

    uvicorn.run(app, **uvicorn_config)


if __name__ == "__main__":
    main()