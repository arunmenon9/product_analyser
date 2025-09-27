"""Statistical analysis functionality for product data."""

from typing import Dict, Any, List, Optional
from datetime import datetime

from .database import DatabaseManager
from ..utils.config import get_config
from ..utils.logger import LoggerMixin, log_execution_time
from ..utils.exceptions import AnalysisError, InsufficientDataError, CategoryNotFoundError


class StatisticalAnalyzer(LoggerMixin):
    """Handles all statistical analysis operations."""

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.config = get_config()

    @log_execution_time
    def get_dataset_overview(self) -> Dict[str, Any]:
        """Get high-level dataset statistics."""
        try:
            query = """
            SELECT
                COUNT(*) as total_products,
                COUNT(DISTINCT category) as total_categories,
                ROUND(AVG(rating), 3) as overall_avg_rating,
                ROUND(STDDEV_POP(rating), 3) as overall_rating_std,
                MIN(rating) as min_rating,
                MAX(rating) as max_rating,
                SUM(rating_count) as total_reviews,
                COUNT(CASE WHEN rating >= 4.0 THEN 1 END) as high_rated_products,
                COUNT(CASE WHEN rating < 3.0 THEN 1 END) as low_rated_products
            FROM products
            WHERE rating IS NOT NULL
            """

            result = self.db_manager.fetch_one(query)

            if not result or result[0] == 0:
                raise InsufficientDataError("No product data available for analysis")

            return {
                'total_products': int(result[0]),
                'total_categories': int(result[1]),
                'overall_avg_rating': float(result[2]),
                'overall_rating_std': float(result[3]),
                'rating_range': [float(result[4]), float(result[5])],
                'total_reviews': int(result[6]),
                'rating_distribution': {
                    'high_rated': int(result[7]),  # >= 4.0
                    'low_rated': int(result[8])    # < 3.0
                }
            }

        except Exception as e:
            self.logger.error(f"Failed to get dataset overview: {e}")
            raise AnalysisError(f"Failed to get dataset overview: {e}")

    @log_execution_time
    def calculate_category_statistics(self) -> Dict[str, Any]:
        """Calculate comprehensive category statistics."""
        try:
            self.logger.info("Calculating category statistics...")

            # Calculate detailed statistics per category
            query = """
            WITH category_base_stats AS (
                SELECT
                    category,
                    COUNT(*) as total_products,
                    SUM(rating_count) as total_reviews,
                    AVG(rating) as avg_rating,
                    STDDEV_POP(rating) as rating_std,
                    VAR_POP(rating) as rating_variance,
                    MIN(rating) as min_rating,
                    MAX(rating) as max_rating,
                    PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY rating) as rating_q1,
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY rating) as rating_median,
                    PERCENTILE_CONT(0.75) WITHIN GROUP (ORDER BY rating) as rating_q3
                FROM products
                WHERE rating IS NOT NULL AND category IS NOT NULL
                GROUP BY category
                HAVING COUNT(*) >= ?
            ),
            overall_stats AS (
                SELECT
                    AVG(rating) as overall_mean,
                    STDDEV_POP(rating) as overall_std
                FROM products
                WHERE rating IS NOT NULL
            )
            SELECT
                c.*,
                (c.avg_rating - o.overall_mean) / NULLIF(o.overall_std, 0) as z_score,
                CASE
                    WHEN (c.avg_rating - o.overall_mean) / NULLIF(o.overall_std, 0) > 1.5 THEN 'High Performer'
                    WHEN (c.avg_rating - o.overall_mean) / NULLIF(o.overall_std, 0) > 0.5 THEN 'Above Average'
                    WHEN (c.avg_rating - o.overall_mean) / NULLIF(o.overall_std, 0) > -0.5 THEN 'Average'
                    WHEN (c.avg_rating - o.overall_mean) / NULLIF(o.overall_std, 0) > -1.5 THEN 'Below Average'
                    ELSE 'Poor Performer'
                END as performance_tier
            FROM category_base_stats c
            CROSS JOIN overall_stats o
            ORDER BY c.avg_rating DESC
            """

            results = self.db_manager.fetch_df(query, [self.config.analysis.min_category_size])

            if len(results) == 0:
                raise InsufficientDataError("No categories with sufficient data for analysis")

            # Update materialized stats table
            self._update_category_stats_table(results)

            # Convert to dictionary format
            category_stats = {}
            for _, row in results.iterrows():
                category_stats[row['category']] = {
                    'avg_rating': float(row['avg_rating']),
                    'rating_std': float(row['rating_std']),
                    'rating_variance': float(row['rating_variance']),
                    'total_products': int(row['total_products']),
                    'total_reviews': int(row['total_reviews']),
                    'z_score': float(row['z_score']),
                    'performance_tier': row['performance_tier'],
                    'rating_range': {
                        'min': float(row['min_rating']),
                        'max': float(row['max_rating']),
                        'q1': float(row['rating_q1']),
                        'median': float(row['rating_median']),
                        'q3': float(row['rating_q3'])
                    }
                }

            # Cache results
            self.db_manager.cache_results('category_statistics', 'latest', category_stats)

            self.logger.info(f"Category statistics calculated for {len(category_stats)} categories")
            return category_stats

        except Exception as e:
            self.logger.error(f"Failed to calculate category statistics: {e}")
            raise AnalysisError(f"Failed to calculate category statistics: {e}")

    def _update_category_stats_table(self, stats_df) -> None:
        """Update the materialized category stats table."""
        try:
            # Clear existing data
            self.db_manager.execute_query("DELETE FROM category_stats")

            # Insert new data
            for _, row in stats_df.iterrows():
                self.db_manager.execute_query("""
                    INSERT INTO category_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """, [
                    row['category'], row['avg_rating'], row['rating_std'],
                    row['rating_variance'], row['total_products'], row['total_reviews'],
                    row['z_score'], row['performance_tier']
                ])

        except Exception as e:
            self.logger.warning(f"Failed to update category stats table: {e}")

    @log_execution_time
    def analyze_rating_variability(self) -> Dict[str, Any]:
        """Analyze rating variability across categories."""
        try:
            self.logger.info("Analyzing rating variability...")

            query = """
            SELECT
                category,
                avg_rating,
                rating_std,
                rating_variance,
                total_products,
                RANK() OVER (ORDER BY rating_std DESC) as std_rank_high,
                RANK() OVER (ORDER BY rating_std ASC) as std_rank_low
            FROM category_stats
            WHERE rating_std IS NOT NULL
            ORDER BY rating_std DESC
            """

            results = self.db_manager.fetch_df(query)

            if len(results) == 0:
                raise InsufficientDataError("No category statistics available for variability analysis")

            # Identify extremes
            highest_variability = results.head(5).to_dict('records')
            lowest_variability = results.tail(5).to_dict('records')

            variability_analysis = {
                'highest_variability_categories': [
                    {
                        'category': row['category'],
                        'avg_rating': float(row['avg_rating']),
                        'standard_deviation': float(row['rating_std']),
                        'variance': float(row['rating_variance']),
                        'total_products': int(row['total_products']),
                        'variability_rank': int(row['std_rank_high'])
                    }
                    for row in highest_variability
                ],
                'lowest_variability_categories': [
                    {
                        'category': row['category'],
                        'avg_rating': float(row['avg_rating']),
                        'standard_deviation': float(row['rating_std']),
                        'variance': float(row['rating_variance']),
                        'total_products': int(row['total_products']),
                        'consistency_rank': int(row['std_rank_low'])
                    }
                    for row in lowest_variability
                ],
                'analysis_insights': self._generate_variability_insights(results)
            }

            # Cache results
            self.db_manager.cache_results('variability_analysis', 'latest', variability_analysis)

            return variability_analysis

        except Exception as e:
            self.logger.error(f"Failed to analyze rating variability: {e}")
            raise AnalysisError(f"Failed to analyze rating variability: {e}")

    def _generate_variability_insights(self, variability_df) -> List[str]:
        """Generate insights about rating variability patterns."""
        insights = []

        if len(variability_df) > 0:
            highest_var_category = variability_df.iloc[0]
            lowest_var_category = variability_df.iloc[-1]

            insights.append(
                f"'{highest_var_category['category']}' has the highest rating variability "
                f"(std: {highest_var_category['rating_std']:.3f})"
            )
            insights.append(
                f"'{lowest_var_category['category']}' has the most consistent ratings "
                f"(std: {lowest_var_category['rating_std']:.3f})"
            )

            # Calculate variability ratio
            var_ratio = highest_var_category['rating_std'] / max(lowest_var_category['rating_std'], 0.001)
            insights.append(f"Rating variability spans a {var_ratio:.1f}x range across categories")

            # Identify patterns
            high_var_categories = variability_df[variability_df['rating_std'] > 1.0]
            if len(high_var_categories) > 0:
                insights.append(
                    f"{len(high_var_categories)} categories show high variability (std > 1.0), "
                    f"suggesting potential quality control issues"
                )

        return insights

    @log_execution_time
    def statistical_significance_analysis(self, significance_threshold: float = None) -> Dict[str, Any]:
        """Identify categories with statistically significant ratings."""
        try:
            self.logger.info("Performing statistical significance analysis...")

            if significance_threshold is None:
                significance_threshold = self.config.analysis.significance_threshold

            # Categories with significant deviation from overall mean
            query = """
            WITH significance_test AS (
                SELECT
                    category,
                    avg_rating,
                    rating_std,
                    total_products,
                    z_score,
                    performance_tier,
                    ABS(z_score) as abs_z_score,
                    CASE
                        WHEN ABS(z_score) > 2.576 THEN 'p < 0.01 (highly significant)'
                        WHEN ABS(z_score) > 1.960 THEN 'p < 0.05 (significant)'
                        WHEN ABS(z_score) > 1.645 THEN 'p < 0.10 (marginally significant)'
                        ELSE 'not significant'
                    END as significance_level
                FROM category_stats
            )
            SELECT *
            FROM significance_test
            WHERE abs_z_score > 1.645  -- At least marginally significant
            ORDER BY abs_z_score DESC
            """

            results = self.db_manager.fetch_df(query)

            significant_high = results[results['z_score'] > 0].head(10).to_dict('records')
            significant_low = results[results['z_score'] < 0].head(10).to_dict('records')

            significance_analysis = {
                'significantly_high_rated_categories': [
                    {
                        'category': row['category'],
                        'avg_rating': float(row['avg_rating']),
                        'z_score': float(row['z_score']),
                        'significance_level': row['significance_level'],
                        'performance_tier': row['performance_tier'],
                        'total_products': int(row['total_products'])
                    }
                    for row in significant_high
                ],
                'significantly_low_rated_categories': [
                    {
                        'category': row['category'],
                        'avg_rating': float(row['avg_rating']),
                        'z_score': float(row['z_score']),
                        'significance_level': row['significance_level'],
                        'performance_tier': row['performance_tier'],
                        'total_products': int(row['total_products'])
                    }
                    for row in significant_low
                ],
                'methodology': {
                    'test_type': 'Z-score analysis',
                    'significance_threshold': significance_threshold,
                    'interpretation': 'Categories with |z-score| > 1.96 are significant at p < 0.05'
                }
            }

            # Cache results
            self.db_manager.cache_results('significance_analysis', 'latest', significance_analysis)

            return significance_analysis

        except Exception as e:
            self.logger.error(f"Failed to perform significance analysis: {e}")
            raise AnalysisError(f"Failed to perform significance analysis: {e}")

    def generate_insights(self, category_stats: Dict[str, Any],
                         variability_analysis: Dict[str, Any],
                         significance_analysis: Dict[str, Any]) -> List[str]:
        """Generate key business insights from the analysis."""
        insights = []

        try:
            # Top performer insight
            if category_stats:
                top_category = max(category_stats.items(), key=lambda x: x[1]['avg_rating'])
                insights.append(
                    f"'{top_category[0]}' is the highest-rated category with "
                    f"{top_category[1]['avg_rating']:.2f} average rating"
                )

            # Variability insights
            if variability_analysis['highest_variability_categories']:
                high_var = variability_analysis['highest_variability_categories'][0]
                insights.append(
                    f"'{high_var['category']}' shows highest rating inconsistency "
                    f"(std: {high_var['standard_deviation']:.3f}), suggesting quality control issues"
                )

            # Statistical significance insights
            if significance_analysis['significantly_high_rated_categories']:
                sig_high = significance_analysis['significantly_high_rated_categories'][0]
                insights.append(
                    f"'{sig_high['category']}' significantly outperforms average "
                    f"(z-score: {sig_high['z_score']:.2f})"
                )

            # Performance distribution insights
            performance_tiers = {}
            for category, stats in category_stats.items():
                tier = stats['performance_tier']
                performance_tiers[tier] = performance_tiers.get(tier, 0) + 1

            if performance_tiers:
                total_categories = len(category_stats)
                high_performers = performance_tiers.get('High Performer', 0)
                if high_performers > 0:
                    percentage = (high_performers / total_categories) * 100
                    insights.append(
                        f"{high_performers} categories ({percentage:.1f}%) are classified as 'High Performers'"
                    )

        except Exception as e:
            self.logger.warning(f"Failed to generate some insights: {e}")

        return insights

    def get_category_details(self, category_name: str) -> Optional[Dict[str, Any]]:
        """Get detailed analysis for a specific category."""
        try:
            query = "SELECT * FROM category_stats WHERE category = ?"
            result = self.db_manager.fetch_one(query, [category_name])

            if not result:
                available_categories = self._get_available_categories()
                raise CategoryNotFoundError(category_name, available_categories)

            # Get product distribution for this category
            dist_query = """
            SELECT
                CASE
                    WHEN rating >= 4.5 THEN '4.5-5.0'
                    WHEN rating >= 4.0 THEN '4.0-4.4'
                    WHEN rating >= 3.5 THEN '3.5-3.9'
                    WHEN rating >= 3.0 THEN '3.0-3.4'
                    WHEN rating >= 2.5 THEN '2.5-2.9'
                    ELSE '1.0-2.4'
                END as rating_bucket,
                COUNT(*) as product_count
            FROM products
            WHERE category = ?
            GROUP BY rating_bucket
            ORDER BY rating_bucket DESC
            """

            dist_results = self.db_manager.fetch_all(dist_query, [category_name])

            return {
                'category': result[0],
                'statistics': {
                    'avg_rating': float(result[1]),
                    'std_deviation': float(result[2]),
                    'variance': float(result[3]),
                    'total_products': int(result[4]),
                    'total_reviews': int(result[5]),
                    'z_score': float(result[6]),
                    'performance_tier': result[7],
                    'last_updated': result[8]
                },
                'rating_distribution': [
                    {
                        'rating_range': row[0],
                        'product_count': int(row[1])
                    }
                    for row in dist_results
                ]
            }

        except CategoryNotFoundError:
            raise
        except Exception as e:
            self.logger.error(f"Failed to get category details for '{category_name}': {e}")
            raise AnalysisError(f"Failed to get category details: {e}")

    def search_categories(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Search categories by name."""
        try:
            search_query = """
            SELECT category, avg_rating, total_products, performance_tier
            FROM category_stats
            WHERE LOWER(category) LIKE LOWER(?)
            ORDER BY total_products DESC
            LIMIT ?
            """

            results = self.db_manager.fetch_all(search_query, [f'%{query}%', limit])

            return [
                {
                    'category': row[0],
                    'avg_rating': float(row[1]),
                    'product_count': int(row[2]),
                    'performance_tier': row[3]
                }
                for row in results
            ]

        except Exception as e:
            self.logger.error(f"Failed to search categories: {e}")
            raise AnalysisError(f"Failed to search categories: {e}")

    def _get_available_categories(self) -> List[str]:
        """Get list of all available categories."""
        try:
            query = "SELECT category FROM category_stats ORDER BY category"
            results = self.db_manager.fetch_all(query)
            return [row[0] for row in results]
        except Exception:
            return []