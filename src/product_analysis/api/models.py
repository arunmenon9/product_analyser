"""Pydantic models for API request/response validation."""

from typing import List, Optional, Dict, Any, Union
from datetime import datetime
from pydantic import BaseModel, Field, validator


class IngestionRequest(BaseModel):
    """Request model for data ingestion."""
    source_type: str = Field(..., description="Type of data source: 'csv', 'url'")
    source_path: str = Field(..., description="Path to CSV file or URL")
    force_download: bool = Field(False, description="Force re-download if source is URL")
    validate_schema: bool = Field(True, description="Validate CSV schema before ingestion")

    @validator('source_type')
    def validate_source_type(cls, v):
        if v not in ['csv', 'url']:
            raise ValueError('source_type must be either "csv" or "url"')
        return v


class IngestionResponse(BaseModel):
    """Response model for data ingestion."""
    status: str
    total_rows_ingested: int
    ingestion_time_seconds: float
    rows_per_second: float
    column_mapping: Optional[Dict[str, Optional[str]]] = None
    error: Optional[str] = None


class CategoryStatistics(BaseModel):
    """Model for category statistics."""
    avg_rating: float
    rating_std: float
    rating_variance: float
    total_products: int
    total_reviews: int
    z_score: float
    performance_tier: str
    rating_range: Dict[str, float]


class VariabilityCategory(BaseModel):
    """Model for variability analysis category."""
    category: str
    avg_rating: float
    standard_deviation: float
    variance: float
    total_products: int
    variability_rank: Optional[int] = None
    consistency_rank: Optional[int] = None


class VariabilityAnalysis(BaseModel):
    """Model for rating variability analysis."""
    highest_variability_categories: List[VariabilityCategory]
    lowest_variability_categories: List[VariabilityCategory]
    analysis_insights: List[str]


class SignificantCategory(BaseModel):
    """Model for statistically significant category."""
    category: str
    avg_rating: float
    z_score: float
    significance_level: str
    performance_tier: str
    total_products: int


class SignificanceAnalysis(BaseModel):
    """Model for statistical significance analysis."""
    significantly_high_rated_categories: List[SignificantCategory]
    significantly_low_rated_categories: List[SignificantCategory]
    methodology: Dict[str, Union[str, float]]


class DatasetOverview(BaseModel):
    """Model for dataset overview."""
    total_products: int
    total_categories: int
    overall_avg_rating: float
    overall_rating_std: float
    rating_range: List[float]
    total_reviews: int
    rating_distribution: Dict[str, int]


class AnalysisMetadata(BaseModel):
    """Model for analysis metadata."""
    generated_at: datetime
    engine_version: str
    product_count: int
    category_count: int


class ComprehensiveAnalysis(BaseModel):
    """Model for comprehensive analysis results."""
    analysis_metadata: AnalysisMetadata
    dataset_overview: DatasetOverview
    category_statistics: Dict[str, CategoryStatistics]
    variability_analysis: VariabilityAnalysis
    significance_analysis: SignificanceAnalysis
    key_insights: List[str]


class CategoryDetails(BaseModel):
    """Model for detailed category information."""
    category: str
    statistics: Dict[str, Union[float, int, str, datetime]]
    rating_distribution: List[Dict[str, Union[str, int]]]


class CategorySearchResult(BaseModel):
    """Model for category search results."""
    category: str
    avg_rating: float
    product_count: int
    performance_tier: str


class DatabaseStats(BaseModel):
    """Model for database statistics."""
    total_products: int
    total_categories: int
    database_size_mb: float
    cache_entries: int


class ErrorResponse(BaseModel):
    """Model for error responses."""
    error: str
    error_type: str
    details: Optional[Dict[str, Any]] = None
    timestamp: datetime = Field(default_factory=datetime.now)


class HealthCheck(BaseModel):
    """Model for health check response."""
    status: str
    timestamp: datetime
    version: str
    database_status: str
    uptime_seconds: float


class AnalysisRequest(BaseModel):
    """Request model for running analysis."""
    cache_results: bool = Field(True, description="Whether to cache analysis results")
    force_refresh: bool = Field(False, description="Force refresh even if cached results exist")


class ExportRequest(BaseModel):
    """Request model for exporting results."""
    output_format: str = Field("json", description="Output format: json, csv")
    include_metadata: bool = Field(True, description="Include analysis metadata")
    include_insights: bool = Field(True, description="Include generated insights")

    @validator('output_format')
    def validate_output_format(cls, v):
        if v not in ['json', 'csv']:
            raise ValueError('output_format must be either "json" or "csv"')
        return v


class CategoryQuery(BaseModel):
    """Query parameters for category search."""
    query: str = Field(..., description="Search query string")
    limit: int = Field(10, ge=1, le=100, description="Maximum number of results")


class PaginationParams(BaseModel):
    """Model for pagination parameters."""
    page: int = Field(1, ge=1, description="Page number")
    page_size: int = Field(20, ge=1, le=100, description="Number of items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class PaginatedResponse(BaseModel):
    """Model for paginated responses."""
    items: List[Any]
    total_count: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_previous: bool

    @validator('total_pages', pre=True, always=True)
    def calculate_total_pages(cls, v, values):
        total_count = values.get('total_count', 0)
        page_size = values.get('page_size', 20)
        return max(1, (total_count + page_size - 1) // page_size)

    @validator('has_next', pre=True, always=True)
    def calculate_has_next(cls, v, values):
        page = values.get('page', 1)
        total_pages = values.get('total_pages', 1)
        return page < total_pages

    @validator('has_previous', pre=True, always=True)
    def calculate_has_previous(cls, v, values):
        page = values.get('page', 1)
        return page > 1