"""Main product analysis engine with statistical analysis capabilities."""

import os
import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path

from .database import DatabaseManager
from .statistics import StatisticalAnalyzer
from ..ingestion.csv_parser import CSVParser
from ..utils.config import get_config
from ..utils.logger import LoggerMixin, log_execution_time
from ..utils.exceptions import IngestionError, AnalysisError, DatabaseError


class ProductAnalysisEngine(LoggerMixin):
    """
    Main product analysis engine coordinating data ingestion,
    statistical analysis, and result generation.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.config = get_config()
        self.db_manager = DatabaseManager(db_path)
        self.csv_parser = CSVParser()
        self.statistics = StatisticalAnalyzer(self.db_manager)

        # Initialize database schema
        self.db_manager.initialize_schema()
        self.logger.info("ProductAnalysisEngine initialized successfully")

    @log_execution_time
    def ingest_data_from_url(self, url: str, local_path: Optional[str] = None,
                           force_download: bool = False) -> Dict[str, Any]:
        """Download and ingest data from URL."""
        try:
            # Determine local path
            if local_path is None:
                filename = url.split('/')[-1] if '/' in url else 'dataset.csv'
                if not filename.endswith('.csv'):
                    filename += '.csv'
                local_path = f"data/{filename}"

            # Download file
            csv_path = self.csv_parser.download_file(url, local_path, force_download)

            # Ingest the downloaded file
            return self.ingest_data_from_csv(csv_path)

        except Exception as e:
            self.logger.error(f"Failed to ingest data from URL {url}: {e}")
            raise IngestionError(f"Failed to ingest data from URL: {e}")

    @log_execution_time
    def ingest_data_from_csv(self, csv_path: str, validate_schema: bool = True) -> Dict[str, Any]:
        """Ingest data from CSV file."""
        try:
            self.logger.info(f"Starting data ingestion from {csv_path}")

            if not os.path.exists(csv_path):
                raise IngestionError(f"CSV file not found: {csv_path}")

            # Analyze schema if requested
            if validate_schema:
                schema_info = self.csv_parser.analyze_schema(csv_path)
                self.logger.info(f"Schema analysis: {schema_info['total_rows']} rows, {schema_info['columns']} columns")

            # Clear existing data
            self.db_manager.clear_products()

            # Get column mapping and build ingestion query
            column_mapping = self.csv_parser.get_column_mapping(csv_path)
            query = self.csv_parser.build_ingestion_query(csv_path, column_mapping)

            # Execute ingestion
            start_time = datetime.now()
            self.db_manager.execute_query(query)
            ingestion_time = (datetime.now() - start_time).total_seconds()

            # Get ingestion statistics
            total_rows = self.db_manager.get_product_count()
            rows_per_second = round(total_rows / max(ingestion_time, 0.1), 2)

            stats = {
                'total_rows_ingested': total_rows,
                'ingestion_time_seconds': round(ingestion_time, 2),
                'rows_per_second': rows_per_second,
                'status': 'success',
                'column_mapping': column_mapping
            }

            self.logger.info(f"Data ingestion completed: {stats}")
            return stats

        except Exception as e:
            self.logger.error(f"Data ingestion failed: {e}")
            return {
                'total_rows_ingested': 0,
                'status': 'failed',
                'error': str(e)
            }

    def run_analysis(self, cache_results: bool = True) -> Dict[str, Any]:
        """Run complete statistical analysis."""
        try:
            self.logger.info("Starting comprehensive analysis")

            # Check if we have data
            product_count = self.db_manager.get_product_count()
            if product_count == 0:
                raise AnalysisError("No product data available for analysis")

            # Run all analyses
            analyses = {
                'dataset_overview': self.statistics.get_dataset_overview(),
                'category_statistics': self.statistics.calculate_category_statistics(),
                'variability_analysis': self.statistics.analyze_rating_variability(),
                'significance_analysis': self.statistics.statistical_significance_analysis(),
            }

            # Generate insights
            insights = self.statistics.generate_insights(
                analyses['category_statistics'],
                analyses['variability_analysis'],
                analyses['significance_analysis']
            )

            # Compile comprehensive report
            report = {
                'analysis_metadata': {
                    'generated_at': datetime.now().isoformat(),
                    'engine_version': '2.0.0',
                    'product_count': product_count,
                    'category_count': self.db_manager.get_category_count()
                },
                **analyses,
                'key_insights': insights
            }

            # Cache results if requested
            if cache_results:
                self.db_manager.cache_results('comprehensive_analysis', 'latest', report)

            self.logger.info("Comprehensive analysis completed successfully")
            return report

        except Exception as e:
            self.logger.error(f"Analysis failed: {e}")
            raise AnalysisError(f"Analysis failed: {e}")

    def export_results(self, output_path: str, analysis_results: Optional[Dict[str, Any]] = None) -> str:
        """Export analysis results to JSON file."""
        try:
            # Get results if not provided
            if analysis_results is None:
                analysis_results = self.run_analysis()

            # Ensure output directory exists
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)

            # Write results
            with open(output_path, 'w') as f:
                json.dump(analysis_results, f, indent=2, default=str)

            self.logger.info(f"Analysis results exported to {output_path}")
            return output_path

        except Exception as e:
            self.logger.error(f"Failed to export results: {e}")
            raise AnalysisError(f"Failed to export results: {e}")

    def get_category_details(self, category_name: str) -> Optional[Dict[str, Any]]:
        """Get detailed analysis for a specific category."""
        return self.statistics.get_category_details(category_name)

    def search_categories(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search categories by name."""
        return self.statistics.search_categories(query, limit)

    def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics."""
        return self.db_manager.get_database_stats()

    def cleanup_cache(self) -> None:
        """Clean up expired cache entries."""
        self.db_manager.cleanup_expired_cache()

    def close(self) -> None:
        """Close all connections and cleanup resources."""
        self.db_manager.close()
        self.logger.info("ProductAnalysisEngine closed")

    def __enter__(self):
        """Context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()

    # Convenience methods for common operations
    def quick_analysis(self, csv_path: str) -> Dict[str, Any]:
        """Run a quick analysis on a CSV file."""
        ingestion_stats = self.ingest_data_from_csv(csv_path)
        if ingestion_stats['status'] == 'failed':
            raise IngestionError(f"Failed to ingest data: {ingestion_stats.get('error')}")

        return self.run_analysis()

    def analyze_url(self, url: str) -> Dict[str, Any]:
        """Download from URL and run analysis."""
        ingestion_stats = self.ingest_data_from_url(url)
        if ingestion_stats['status'] == 'failed':
            raise IngestionError(f"Failed to ingest data: {ingestion_stats.get('error')}")

        return self.run_analysis()