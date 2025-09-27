# Product Analysis Service

A high-performance, production-ready product analysis service built with FastAPI and DuckDB for statistical analysis of product ratings and categories.

## 🚀 Quick Start with Docker

```bash
# Clone and setup
git clone <repository-url>
cd product-analysis-service

# Start the service
docker-compose up -d

# Access the service
open http://localhost:8000/docs
```

## 📋 Features

### ✅ Data Analysis Capabilities
- **Category Performance**: Average ratings, statistical significance, performance tiers
- **Rating Variability**: Standard deviation, variance analysis, consistency metrics
- **Statistical Testing**: Z-score analysis, significance detection (p < 0.05)
- **Business Insights**: Automated insight generation for decision-making

### ✅ Production-Ready Architecture
- **FastAPI Framework**: Modern, high-performance Python web framework
- **DuckDB Engine**: Columnar database for analytical workloads (149K+ rows/second)
- **Docker Support**: Multi-stage builds, development and production configurations
- **Comprehensive Logging**: Structured logging with rotation and levels
- **Configuration Management**: Environment-based configuration with YAML support

### ✅ API Features
- **RESTful Endpoints**: OpenAPI/Swagger documentation
- **Data Ingestion**: CSV upload, URL download, schema auto-detection
- **Caching System**: Intelligent caching for performance optimization
- **Error Handling**: Comprehensive error responses with details
- **Health Checks**: Kubernetes-ready health endpoints

## 🏗️ Architecture

```
┌─────────────────┐    ┌─────────────────┐
│   FastAPI App   │────│   DuckDB Engine │
│  (API Layer)    │    │ (Analytics DB)  │
└─────────────────┘    └─────────────────┘
         │                       │
         │                       │
    ┌─────────┐              ┌─────────┐
    │ Business│              │ Column  │
    │ Logic   │              │ Storage │
    └─────────┘              └─────────┘
```

### Directory Structure
```
product-analysis-service/
├── src/product_analysis/          # Main application package
│   ├── core/                      # Business logic
│   │   ├── engine.py              # Main analysis engine
│   │   ├── database.py            # Database operations
│   │   └── statistics.py          # Statistical calculations
│   ├── ingestion/                 # Data processing
│   │   └── csv_parser.py          # CSV handling & schema detection
│   ├── api/                       # API layer
│   │   ├── routes.py              # FastAPI endpoints
│   │   └── models.py              # Pydantic models
│   ├── utils/                     # Utilities
│   │   ├── config.py              # Configuration management
│   │   ├── logger.py              # Logging setup
│   │   └── exceptions.py          # Custom exceptions
│   └── main.py                    # Application entry point
├── config/                        # Configuration files
├── docker-compose.yml             # Docker orchestration
└── Dockerfile                     # Multi-stage Docker build
```

## 📊 API Usage

### Data Ingestion
```bash
# Upload CSV file
curl -X POST "http://localhost:8000/api/v1/ingest" \
  -H "Content-Type: application/json" \
  -d '{
    "source_type": "csv",
    "source_path": "/path/to/your/data.csv"
  }'

# Download from URL
curl -X POST "http://localhost:8000/api/v1/ingest" \
  -H "Content-Type: application/json" \
  -d '{
    "source_type": "url",
    "source_path": "https://example.com/dataset.csv"
  }'
```

### Analysis Operations
```bash
# Run comprehensive analysis
curl -X POST "http://localhost:8000/api/v1/analyze"

# Get analysis results
curl "http://localhost:8000/api/v1/analysis"

# Get category details
curl "http://localhost:8000/api/v1/categories/Electronics"

# Search categories
curl "http://localhost:8000/api/v1/categories/search?q=electronics&limit=5"
```

### System Operations
```bash
# Health check
curl "http://localhost:8000/health"

# Database statistics
curl "http://localhost:8000/api/v1/stats"

# Clear cache
curl -X POST "http://localhost:8000/api/v1/cache/clear"
```

## 🔧 Configuration

### Environment Variables
```bash
# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
API_DEBUG=false

# Database Configuration
DATABASE_PATH=data/production.duckdb
DATABASE_CHUNK_SIZE=100000
DATABASE_MAX_MEMORY=4GB

# Logging Configuration
LOG_LEVEL=INFO
LOG_FILE=logs/app.log

# Analysis Configuration
SIGNIFICANCE_THRESHOLD=0.05
MIN_CATEGORY_SIZE=5
CACHE_TTL=3600
```

### Configuration Files
- `config/development.yaml` - Development settings
- `config/production.yaml` - Production settings

## 📈 Performance

### Benchmarks
- **Ingestion Speed**: 149,000+ rows/second (1M products in ~7 seconds)
- **Analysis Speed**: Category statistics for 296 categories in <2 seconds
- **Memory Usage**: ~50MB RAM for 1M products (columnar storage)
- **API Response**: <100ms for cached results, <2s for fresh analysis

### Scalability Features
- **Horizontal Scaling**: Stateless API design, Docker Swarm/K8s ready
- **Caching Layer**: In-memory caching with TTL
- **Resource Management**: Configurable memory limits and connection pooling

## 🔒 Security

### Production Security Features
- **CORS Configuration**: Configurable origin restrictions
- **Security Headers**: XSS, CSRF, clickjacking protection
- **Health Checks**: Kubernetes-style readiness/liveness probes

## 🚀 Deployment Options

### Docker Compose (Recommended)
```bash
# Start the service
docker-compose up -d

# View logs
docker-compose logs -f

# Stop the service
docker-compose down
```


### Manual Installation
```bash
# Install dependencies
pip install -r requirements/production.txt

# Install package
pip install .

# Run with gunicorn
gunicorn --bind 0.0.0.0:8000 --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  product_analysis.main:app
```

## 📋 CSV Data Requirements

### Required Columns (Auto-detected)
- **Rating Column**: `rating`, `stars`, `score`, `average_rating`
- **Category Column**: `category`, `main_category`, `department`

### Optional Columns (Auto-mapped)
- **Product ID**: `id`, `asin`, `product_id`
- **Title**: `title`, `name`, `product_name`
- **Price**: `price`, `current_price`, `sale_price`
- **Review Count**: `reviews`, `review_count`, `rating_count`

### Example CSV Formats

**Amazon Format:**
```csv
asin,title,main_category,average_rating,number_of_reviews,price
B001,Product A,Electronics,4.5,100,29.99
```

**Generic E-commerce:**
```csv
product_id,name,category,rating,review_count,current_price
P001,Widget X,Tech,4.3,80,19.99
```

**Minimal Format:**
```csv
id,category,stars
1,Electronics,4.5
```

## 📖 API Documentation

When running the service:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI Schema**: http://localhost:8000/openapi.json

## 🔧 Development

### Local Development Setup
```bash
# For development with hot reload, modify docker-compose.yml:
# Change target from 'production' to 'development'
# Add volume mount: ./src:/app/src:ro
# Change command to: uvicorn product_analysis.main:app --host 0.0.0.0 --port 8000 --reload

docker-compose up -d
```

