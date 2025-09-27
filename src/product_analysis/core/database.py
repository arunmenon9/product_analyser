"""Database operations and connection management."""

import json
from typing import Dict, Any, Optional, List
from contextlib import contextmanager
import duckdb

from ..utils.config import get_config
from ..utils.logger import LoggerMixin, log_execution_time
from ..utils.exceptions import DatabaseError


class DatabaseManager(LoggerMixin):
    """Manages DuckDB database operations."""

    def __init__(self, db_path: Optional[str] = None):
        self.config = get_config()
        self.db_path = db_path or self.config.database.path
        self._connection = None
        self.logger.info(f"Initialized DatabaseManager with path: {self.db_path}")

    @property
    def connection(self) -> duckdb.DuckDBPyConnection:
        """Get or create database connection."""
        if self._connection is None:
            try:
                self._connection = duckdb.connect(self.db_path)
                self._configure_connection()
                self.logger.info("Database connection established")
            except Exception as e:
                self.logger.error(f"Failed to connect to database: {e}")
                raise DatabaseError(f"Failed to connect to database: {e}")
        return self._connection

    def _configure_connection(self) -> None:
        """Configure database connection settings."""
        try:
            # Set memory limit
            self.connection.execute(f"SET memory_limit='{self.config.database.max_memory}'")
            # Set other performance settings
            self.connection.execute("SET enable_progress_bar=false")
            self.connection.execute("SET threads=4")  # Use 4 threads for parallel processing
            self.logger.debug("Database connection configured")
        except Exception as e:
            self.logger.warning(f"Failed to configure database connection: {e}")

    @contextmanager
    def transaction(self):
        """Context manager for database transactions."""
        try:
            self.connection.execute("BEGIN TRANSACTION")
            yield self.connection
            self.connection.execute("COMMIT")
            self.logger.debug("Transaction committed")
        except Exception as e:
            self.connection.execute("ROLLBACK")
            self.logger.error(f"Transaction rolled back: {e}")
            raise DatabaseError(f"Transaction failed: {e}")

    @log_execution_time
    def initialize_schema(self) -> None:
        """Initialize database schema."""
        try:
            # Main products table
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id VARCHAR,
                    title TEXT,
                    category TEXT,
                    discounted_price DECIMAL(10,2),
                    actual_price DECIMAL(10,2),
                    discount_percentage DECIMAL(5,2),
                    rating DECIMAL(3,2),
                    rating_count INTEGER,
                    about_product TEXT,
                    user_id VARCHAR,
                    user_name TEXT,
                    review_id VARCHAR,
                    review_title TEXT,
                    review_content TEXT,
                    img_link TEXT,
                    product_link TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Category analysis materialized view for performance
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS category_stats (
                    category TEXT PRIMARY KEY,
                    avg_rating DECIMAL(5,4),
                    rating_std DECIMAL(5,4),
                    rating_variance DECIMAL(8,6),
                    total_products INTEGER,
                    total_reviews INTEGER,
                    z_score DECIMAL(6,4),
                    performance_tier TEXT,
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Analysis results cache
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS analysis_cache (
                    analysis_type TEXT,
                    cache_key TEXT,
                    results JSON,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    expires_at TIMESTAMP,
                    PRIMARY KEY (analysis_type, cache_key)
                )
            """)

            self.logger.info("Database schema initialized successfully")

        except Exception as e:
            self.logger.error(f"Failed to initialize database schema: {e}")
            raise DatabaseError(f"Failed to initialize database schema: {e}")

    def execute_query(self, query: str, parameters: Optional[List] = None) -> Any:
        """Execute a query and return results."""
        try:
            if parameters:
                result = self.connection.execute(query, parameters)
            else:
                result = self.connection.execute(query)
            return result
        except Exception as e:
            self.logger.error(f"Query execution failed: {e}")
            self.logger.debug(f"Failed query: {query}")
            raise DatabaseError(f"Query execution failed: {e}")

    def fetch_one(self, query: str, parameters: Optional[List] = None) -> Optional[Any]:
        """Execute query and fetch one result."""
        result = self.execute_query(query, parameters)
        return result.fetchone()

    def fetch_all(self, query: str, parameters: Optional[List] = None) -> List[Any]:
        """Execute query and fetch all results."""
        result = self.execute_query(query, parameters)
        return result.fetchall()

    def fetch_df(self, query: str, parameters: Optional[List] = None):
        """Execute query and return as DataFrame."""
        result = self.execute_query(query, parameters)
        return result.fetchdf()

    @log_execution_time
    def clear_products(self) -> None:
        """Clear all product data."""
        try:
            self.connection.execute("DELETE FROM products")
            self.connection.execute("DELETE FROM category_stats")
            self.connection.execute("DELETE FROM analysis_cache")
            self.logger.info("Product data cleared")
        except Exception as e:
            self.logger.error(f"Failed to clear product data: {e}")
            raise DatabaseError(f"Failed to clear product data: {e}")

    def get_product_count(self) -> int:
        """Get total number of products."""
        result = self.fetch_one("SELECT COUNT(*) FROM products")
        return result[0] if result else 0

    def get_category_count(self) -> int:
        """Get total number of categories."""
        result = self.fetch_one("SELECT COUNT(DISTINCT category) FROM products")
        return result[0] if result else 0

    def cache_results(self, analysis_type: str, cache_key: str, results: Dict[str, Any]) -> None:
        """Cache analysis results."""
        try:
            # Calculate expiration time (DuckDB syntax)
            expires_at = "NOW() + INTERVAL 1 HOUR"  # Default 1 hour TTL

            self.connection.execute("""
                INSERT OR REPLACE INTO analysis_cache VALUES (?, ?, ?, NOW(), {})
            """.format(expires_at), [analysis_type, cache_key, json.dumps(results, default=str)])

            self.logger.debug(f"Cached results for {analysis_type}:{cache_key}")
        except Exception as e:
            self.logger.warning(f"Failed to cache results: {e}")

    def get_cached_results(self, analysis_type: str, cache_key: str = 'latest') -> Optional[Dict[str, Any]]:
        """Retrieve cached analysis results."""
        try:
            result = self.fetch_one("""
                SELECT results FROM analysis_cache
                WHERE analysis_type = ? AND cache_key = ?
                AND (expires_at IS NULL OR expires_at > NOW())
            """, [analysis_type, cache_key])

            if result:
                return json.loads(result[0])
        except Exception as e:
            self.logger.warning(f"Failed to retrieve cached results: {e}")

        return None

    def cleanup_expired_cache(self) -> None:
        """Clean up expired cache entries."""
        try:
            result = self.execute_query("""
                DELETE FROM analysis_cache
                WHERE expires_at IS NOT NULL AND expires_at <= NOW()
            """)
            self.logger.debug("Expired cache entries cleaned up")
        except Exception as e:
            self.logger.warning(f"Failed to cleanup expired cache: {e}")

    def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        try:
            stats = {
                'total_products': self.get_product_count(),
                'total_categories': self.get_category_count(),
                'database_size_mb': 0,  # Could be calculated from file size
                'cache_entries': 0
            }

            # Get cache count
            cache_result = self.fetch_one("SELECT COUNT(*) FROM analysis_cache")
            if cache_result:
                stats['cache_entries'] = cache_result[0]

            return stats
        except Exception as e:
            self.logger.error(f"Failed to get database stats: {e}")
            return {}

    def close(self) -> None:
        """Close database connection."""
        if self._connection:
            try:
                self._connection.close()
                self._connection = None
                self.logger.info("Database connection closed")
            except Exception as e:
                self.logger.error(f"Error closing database connection: {e}")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()