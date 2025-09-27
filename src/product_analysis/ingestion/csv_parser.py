"""CSV parsing and schema detection functionality."""

import os
import pandas as pd
import requests
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime

from ..utils.logger import LoggerMixin, log_execution_time
from ..utils.exceptions import IngestionError, ValidationError, DataSourceError, SchemaValidationError


class CSVParser(LoggerMixin):
    """Handles CSV file parsing, download, and schema detection."""

    def __init__(self):
        self.column_mappings = self._get_default_column_mappings()

    def _get_default_column_mappings(self) -> Dict[str, List[str]]:
        """Get default column mapping patterns."""
        return {
            'id': ['id', 'asin', 'product_id', 'item_id', 'sku'],
            'title': ['title', 'name', 'product_name', 'product_title'],
            'category': ['category', 'product_category', 'main_category', 'department', 'categoryname'],
            'discounted_price': ['discounted_price', 'price', 'current_price', 'sale_price'],
            'actual_price': ['actual_price', 'original_price', 'list_price', 'retail_price'],
            'discount_percentage': ['discount_percentage', 'discount_percent', 'discount'],
            'rating': ['rating', 'stars', 'score', 'review_score', 'average_rating'],
            'rating_count': ['rating_count', 'review_count', 'number_of_reviews', 'reviews'],
            'about_product': ['about_product', 'description', 'product_description'],
            'user_id': ['user_id', 'reviewer_id', 'customer_id'],
            'user_name': ['user_name', 'reviewer_name', 'customer_name'],
            'review_id': ['review_id'],
            'review_title': ['review_title'],
            'review_content': ['review_content', 'review_text', 'comment'],
            'img_link': ['img_link', 'image_url', 'image_link', 'imgurl'],
            'product_link': ['product_link', 'url', 'product_url', 'producturl']
        }

    @log_execution_time
    def download_file(self, url: str, local_path: str, force_download: bool = False) -> str:
        """Download a file from URL."""
        if os.path.exists(local_path) and not force_download:
            file_size = os.path.getsize(local_path) / (1024 * 1024)  # MB
            self.logger.info(f"Using existing file at {local_path} ({file_size:.1f} MB)")
            return local_path

        if 'kaggle.com' in url:
            self.logger.warning("Kaggle URLs require manual download due to authentication")
            raise DataSourceError(
                "Kaggle datasets require manual download. Please download the CSV file manually.",
                source_type="kaggle",
                source_path=url
            )

        try:
            self.logger.info(f"Starting download from {url}")
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }

            response = requests.get(url, stream=True, headers=headers, timeout=30)
            response.raise_for_status()

            total_size = int(response.headers.get('content-length', 0))
            downloaded_size = 0

            # Ensure directory exists
            Path(local_path).parent.mkdir(parents=True, exist_ok=True)

            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)

                        # Progress update every 10MB
                        if total_size > 0 and downloaded_size % (10 * 1024 * 1024) == 0:
                            progress = (downloaded_size / total_size) * 100
                            self.logger.info(f"Download progress: {progress:.1f}%")

            file_size = os.path.getsize(local_path) / (1024 * 1024)  # MB
            self.logger.info(f"Download completed: {local_path} ({file_size:.1f} MB)")
            return local_path

        except requests.exceptions.RequestException as e:
            self.logger.error(f"Download failed: {e}")
            raise DataSourceError(f"Failed to download from {url}: {e}", source_type="url", source_path=url)

    @log_execution_time
    def analyze_schema(self, csv_path: str, sample_size: int = 1000) -> Dict[str, Any]:
        """Analyze CSV file structure and detect schema."""
        if not os.path.exists(csv_path):
            raise DataSourceError(f"CSV file not found: {csv_path}", source_type="file", source_path=csv_path)

        try:
            # Read sample for analysis
            sample_df = pd.read_csv(csv_path, nrows=sample_size)
            total_rows = self._count_csv_rows(csv_path)

            self.logger.info(f"Analyzing CSV schema: {len(sample_df.columns)} columns, {total_rows} total rows")

            # Required columns for analysis
            required_patterns = {
                'rating': self.column_mappings['rating'],
                'category': self.column_mappings['category'],
                'id': self.column_mappings['id']
            }

            available_columns = [col.lower().strip() for col in sample_df.columns]
            found_required = {}

            # Find matching columns
            for req_type, patterns in required_patterns.items():
                found_required[req_type] = None
                for pattern in patterns:
                    for col in available_columns:
                        if pattern in col:
                            found_required[req_type] = sample_df.columns[available_columns.index(col)]
                            break
                    if found_required[req_type]:
                        break

            has_minimum = all(found_required[key] is not None for key in ['rating', 'category'])

            schema_info = {
                'total_rows': total_rows,
                'sample_rows': len(sample_df),
                'columns': len(sample_df.columns),
                'available_columns': list(sample_df.columns),
                'required_columns_found': found_required,
                'has_minimum_required': has_minimum,
                'sample_data': sample_df.head(3).to_dict('records'),
                'column_types': sample_df.dtypes.to_dict()
            }

            if not has_minimum:
                missing = [k for k, v in found_required.items() if v is None and k in ['rating', 'category']]
                raise SchemaValidationError(
                    f"CSV missing required columns: {missing}",
                    missing_columns=missing,
                    found_columns=list(sample_df.columns)
                )

            self.logger.info(f"Schema analysis completed: {has_minimum}")
            return schema_info

        except pd.errors.ParserError as e:
            self.logger.error(f"CSV parsing error: {e}")
            raise ValidationError(f"Invalid CSV format: {e}")
        except Exception as e:
            self.logger.error(f"Schema analysis failed: {e}")
            raise IngestionError(f"Failed to analyze CSV schema: {e}")

    def _count_csv_rows(self, csv_path: str) -> int:
        """Count total rows in CSV file efficiently."""
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                return sum(1 for _ in f) - 1  # Subtract header row
        except Exception:
            # Fallback to pandas if direct counting fails
            try:
                return len(pd.read_csv(csv_path, usecols=[0]))
            except Exception:
                return 0

    def get_column_mapping(self, csv_path: str) -> Dict[str, Optional[str]]:
        """Get column mapping from CSV to database schema."""
        try:
            # Read CSV headers
            df_sample = pd.read_csv(csv_path, nrows=1)
            csv_columns = [col.lower().strip() for col in df_sample.columns]
            original_columns = list(df_sample.columns)

            column_mapping = {}

            for db_col, patterns in self.column_mappings.items():
                column_mapping[db_col] = None
                for pattern in patterns:
                    for i, csv_col in enumerate(csv_columns):
                        if pattern in csv_col:
                            column_mapping[db_col] = original_columns[i]
                            break
                    if column_mapping[db_col]:
                        break

            # Log mapping results
            self.logger.info("Column mapping results:")
            for db_col, csv_col in column_mapping.items():
                if csv_col:
                    self.logger.info(f"  {db_col} -> {csv_col}")
                else:
                    self.logger.warning(f"  {db_col} -> NOT FOUND (will use defaults)")

            return column_mapping

        except Exception as e:
            self.logger.error(f"Column mapping failed: {e}")
            raise IngestionError(f"Failed to map columns: {e}")

    def build_ingestion_query(self, csv_path: str, column_mapping: Dict[str, Optional[str]]) -> str:
        """Build dynamic SQL query for data ingestion."""
        try:
            def get_column_sql(db_col: str, csv_col: Optional[str], data_type: Optional[str] = None) -> str:
                if csv_col is None:
                    if db_col in ['id', 'title', 'category']:
                        return f"'unknown_{db_col}' as {db_col}"
                    elif data_type == 'decimal':
                        return f"0.0 as {db_col}"
                    elif data_type == 'integer':
                        return f"0 as {db_col}"
                    else:
                        return f"NULL as {db_col}"
                else:
                    if data_type == 'decimal':
                        return f"TRY_CAST(\"{csv_col}\" AS DECIMAL(10,2)) as {db_col}"
                    elif data_type == 'integer':
                        return f"TRY_CAST(\"{csv_col}\" AS INTEGER) as {db_col}"
                    else:
                        return f"\"{csv_col}\" as {db_col}"

            # Build SELECT clause with proper type casting
            select_clauses = [
                get_column_sql('id', column_mapping['id']),
                get_column_sql('title', column_mapping['title']),
                get_column_sql('category', column_mapping['category']),
                get_column_sql('discounted_price', column_mapping['discounted_price'], 'decimal'),
                get_column_sql('actual_price', column_mapping['actual_price'], 'decimal'),
                get_column_sql('discount_percentage', column_mapping['discount_percentage'], 'decimal'),
                get_column_sql('rating', column_mapping['rating'], 'decimal'),
                get_column_sql('rating_count', column_mapping['rating_count'], 'integer'),
                get_column_sql('about_product', column_mapping['about_product']),
                get_column_sql('user_id', column_mapping['user_id']),
                get_column_sql('user_name', column_mapping['user_name']),
                get_column_sql('review_id', column_mapping['review_id']),
                get_column_sql('review_title', column_mapping['review_title']),
                get_column_sql('review_content', column_mapping['review_content']),
                get_column_sql('img_link', column_mapping['img_link']),
                get_column_sql('product_link', column_mapping['product_link']),
                "CURRENT_TIMESTAMP as created_at"
            ]

            # Get the rating column name for WHERE clause
            rating_col = column_mapping['rating'] or 'rating'

            # Build the query
            newline_indent = ',\n            '
            select_clause = newline_indent.join(select_clauses)

            query = f"""
            INSERT INTO products SELECT
                {select_clause}
            FROM read_csv_auto('{csv_path}', header=true)
            WHERE TRY_CAST("{rating_col}" AS DECIMAL(3,2)) IS NOT NULL
            AND TRY_CAST("{rating_col}" AS DECIMAL(3,2)) > 0
            AND TRY_CAST("{rating_col}" AS DECIMAL(3,2)) <= 5
            """

            self.logger.debug(f"Built ingestion query with {len(select_clauses)} columns")
            return query

        except Exception as e:
            self.logger.error(f"Query building failed: {e}")
            raise IngestionError(f"Failed to build ingestion query: {e}")

    def validate_data_quality(self, csv_path: str, sample_size: int = 10000) -> Dict[str, Any]:
        """Validate data quality in the CSV file."""
        try:
            df = pd.read_csv(csv_path, nrows=sample_size)

            # Get column mapping
            column_mapping = self.get_column_mapping(csv_path)
            rating_col = column_mapping.get('rating')
            category_col = column_mapping.get('category')

            quality_report = {
                'total_rows_sampled': len(df),
                'null_counts': {},
                'data_type_issues': [],
                'rating_distribution': {},
                'category_distribution': {},
                'recommendations': []
            }

            # Check for null values
            for col in df.columns:
                null_count = df[col].isnull().sum()
                if null_count > 0:
                    quality_report['null_counts'][col] = null_count

            # Validate ratings if found
            if rating_col and rating_col in df.columns:
                try:
                    ratings = pd.to_numeric(df[rating_col], errors='coerce')
                    valid_ratings = ratings[(ratings >= 1) & (ratings <= 5)]

                    quality_report['rating_distribution'] = {
                        'total_ratings': len(ratings),
                        'valid_ratings': len(valid_ratings),
                        'invalid_ratings': len(ratings) - len(valid_ratings),
                        'mean_rating': float(valid_ratings.mean()) if len(valid_ratings) > 0 else 0,
                        'rating_range': [float(valid_ratings.min()), float(valid_ratings.max())] if len(valid_ratings) > 0 else [0, 0]
                    }

                    if len(valid_ratings) < len(ratings) * 0.9:  # Less than 90% valid
                        quality_report['recommendations'].append("High number of invalid ratings detected")

                except Exception as e:
                    quality_report['data_type_issues'].append(f"Rating column conversion error: {e}")

            # Validate categories if found
            if category_col and category_col in df.columns:
                categories = df[category_col].dropna()
                category_counts = categories.value_counts().head(10)

                quality_report['category_distribution'] = {
                    'total_categories': len(categories.unique()),
                    'top_categories': category_counts.to_dict(),
                    'categories_with_single_product': len(category_counts[category_counts == 1])
                }

            self.logger.info(f"Data quality validation completed for {len(df)} rows")
            return quality_report

        except Exception as e:
            self.logger.error(f"Data quality validation failed: {e}")
            raise ValidationError(f"Data quality validation failed: {e}")