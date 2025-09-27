"""Custom exceptions for the product analysis service."""


class ProductAnalysisError(Exception):
    """Base exception for product analysis service."""
    pass


class DatabaseError(ProductAnalysisError):
    """Database operation errors."""
    pass


class IngestionError(ProductAnalysisError):
    """Data ingestion errors."""
    pass


class ValidationError(ProductAnalysisError):
    """Data validation errors."""
    pass


class ConfigurationError(ProductAnalysisError):
    """Configuration errors."""
    pass


class AnalysisError(ProductAnalysisError):
    """Statistical analysis errors."""
    pass


class APIError(ProductAnalysisError):
    """API-related errors."""
    pass


class SchemaValidationError(ValidationError):
    """CSV schema validation errors."""

    def __init__(self, message: str, missing_columns: list = None, found_columns: list = None):
        super().__init__(message)
        self.missing_columns = missing_columns or []
        self.found_columns = found_columns or []


class InsufficientDataError(AnalysisError):
    """Raised when there's insufficient data for analysis."""

    def __init__(self, message: str, required_minimum: int = None, actual_count: int = None):
        super().__init__(message)
        self.required_minimum = required_minimum
        self.actual_count = actual_count


class CategoryNotFoundError(AnalysisError):
    """Raised when a requested category is not found."""

    def __init__(self, category_name: str, available_categories: list = None):
        message = f"Category '{category_name}' not found"
        if available_categories:
            message += f". Available categories: {', '.join(available_categories[:5])}"
            if len(available_categories) > 5:
                message += f" and {len(available_categories) - 5} more"
        super().__init__(message)
        self.category_name = category_name
        self.available_categories = available_categories or []


class DataSourceError(IngestionError):
    """Errors related to data source access."""

    def __init__(self, message: str, source_type: str = None, source_path: str = None):
        super().__init__(message)
        self.source_type = source_type
        self.source_path = source_path