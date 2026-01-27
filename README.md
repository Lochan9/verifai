# VerifAI — Invoice Intelligence Platform

Enterprise-grade invoice processing with OCR (Document AI), validation, fraud detection, webhooks, and a professional React dashboard.

## ✨ Features

- **Document AI OCR** - Extract 20+ fields from PDF, PNG, or JPG invoices
- **Validation** - Duplicate detection, business rules, data quality checks
- **Fraud Detection** - Anomaly detection and risk scoring (0-100)
- **Webhooks** - Real-time notifications for invoice events
- **Multi-tenant** - Complete data isolation per organization
- **Rate Limiting** - 60 req/min, 1000 req/hour per API key
- **Audit Trail** - Complete processing logs for compliance
- **Professional Dashboard** - React SPA with statistics, search, and filtering

## 📋 Prerequisites

Before you begin, ensure you have the following installed:

- **Python 3.11+** - [Download Python](https://www.python.org/downloads/)
- **Node.js 18+ and npm** - [Download Node.js](https://nodejs.org/)
- **Docker Desktop** - [Download Docker](https://www.docker.com/products/docker-desktop/)
- **Git** - [Download Git](https://git-scm.com/downloads)
- **Google Cloud Platform Account** (for Document AI) - [GCP Console](https://console.cloud.google.com/)

## 🚀 Getting Started

### Step 1: Clone the Repository

```bash
# Clone the repository
git clone https://github.com/Lochan9/verifai.git

# Navigate to the project directory
cd verifai
```

### Step 2: Set Up Environment Variables

1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```

2. Open `.env` in your editor and configure the following variables:

   ```env
   # Database Configuration
   DATABASE_URL=postgresql://postgres:postgres@localhost:5433/verifai
   
   # Redis Configuration (for Celery)
   REDIS_URL=redis://localhost:6379/0
   
   # Google Cloud Document AI
   GOOGLE_CLOUD_PROJECT_ID=your-project-id
   GOOGLE_CLOUD_LOCATION=us
   DOCUMENT_AI_PROCESSOR_ID=your-processor-id
   GOOGLE_APPLICATION_CREDENTIALS=path/to/your/service-account-key.json
   
   # Storage Configuration (S3-compatible)
   STORAGE_TYPE=s3  # or 'local' for local storage
   AWS_ACCESS_KEY_ID=your-access-key
   AWS_SECRET_ACCESS_KEY=your-secret-key
   AWS_REGION=us-east-1
   AWS_BUCKET_NAME=your-bucket-name
   
   # Security
   SECRET_KEY=your-secret-key-here-generate-a-random-string
   JWT_SECRET_KEY=your-jwt-secret-key-here
   JWT_ALGORITHM=HS256
   
   # API Configuration
   API_V1_PREFIX=/api/v1
   CORS_ORIGINS=http://localhost:5173,http://localhost:8000
   ```

   **Important:** 
   - Replace all placeholder values with your actual credentials
   - For Google Cloud Document AI, you'll need to:
     1. Create a GCP project
     2. Enable Document AI API
     3. Create a processor
     4. Download a service account key JSON file
   - Generate secure random strings for `SECRET_KEY` and `JWT_SECRET_KEY`

### Step 3: Start Infrastructure Services

Start PostgreSQL and Redis using Docker Compose:

```bash
# Start services in detached mode
docker-compose up -d

# Verify services are running
docker-compose ps
```

You should see both `verifai_postgres` and `verifai_redis` containers running.

**Optional:** Wait for database to be ready:
```bash
python wait_for_db.py
```

### Step 4: Set Up Python Backend

1. **Create a virtual environment** (recommended):

   **Windows:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

   **macOS/Linux:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Initialize the database:**
   ```bash
   python -c "from database.connection import init_db; init_db()"
   ```

   This creates all necessary database tables.

### Step 5: Set Up Frontend

1. **Navigate to frontend directory:**
   ```bash
   cd frontend
   ```

2. **Install Node.js dependencies:**
   ```bash
   npm install
   ```

3. **Return to project root:**
   ```bash
   cd ..
   ```

### Step 6: Start the Application

You need to run **three services** simultaneously:

#### Terminal 1: API Server

```bash
# Make sure you're in the project root directory
python main.py
```

You should see:
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete.
```

The API will be available at:
- **API:** http://localhost:8000
- **API Docs (Swagger):** http://localhost:8000/docs
- **Health Check:** http://localhost:8000/health

#### Terminal 2: Celery Worker (REQUIRED!)

The Celery worker processes invoices asynchronously. **Without this, invoices will be queued but never processed.**

**Windows:**
```powershell
# Option A: Use helper script (if available)
.\start_celery_worker.ps1

# Option B: Run directly
celery -A tasks.celery_app worker --loglevel=info --pool=solo
```

**macOS/Linux:**
```bash
celery -A tasks.celery_app worker --loglevel=info
```

You should see:
```
[tasks]
  . tasks.process_invoice.process_invoice_task
```

#### Terminal 3: Frontend Development Server (Optional)

For development with hot-reload:

```bash
cd frontend
npm run dev
```

The frontend will be available at: http://localhost:5173

**Note:** The Vite dev server automatically proxies API requests to `http://localhost:8000`.

### Step 7: Get Your API Key

You need an API key to use the API. Choose one of these methods:

#### Option 1: Use the Helper Script (Easiest)

```bash
# After backend is running, in a new terminal:
python get_api_key.py
```

This will create an organization and display your API key.

#### Option 2: Sign Up via Web App

1. Open http://localhost:5173 (dev) or http://localhost:8000 (production)
2. Click **"Get started"** → **"Sign up"** in the modal
3. Enter organization name, email, and password
4. The app stores your API key automatically

#### Option 3: Use API Docs

1. Open http://localhost:8000/docs
2. Find `POST /api/v1/organizations`
3. Click **"Try it out"**
4. Enter:
   ```json
   {
     "name": "My Company",
     "email": "me@example.com"
   }
   ```
5. Click **"Execute"**
6. Copy the `api_key` from the response

#### Option 4: Use curl

```bash
curl -X POST http://localhost:8000/api/v1/organizations \
  -H "Content-Type: application/json" \
  -d '{"name": "My Company", "email": "me@example.com"}'
```

Save the `api_key` from the response!

## 📖 Usage Examples

### Upload an Invoice

```bash
curl -X POST http://localhost:8000/api/v1/invoices/upload \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -F "file=@/path/to/invoice.pdf"
```

### List Invoices

```bash
curl -X GET http://localhost:8000/api/v1/invoices \
  -H "X-API-Key: YOUR_API_KEY_HERE"
```

### Get Invoice Details

```bash
curl -X GET http://localhost:8000/api/v1/invoices/{invoice_id} \
  -H "X-API-Key: YOUR_API_KEY_HERE"
```

## 🏗️ Project Structure

```
verifai/
├── database/           # Database models and connection
│   ├── connection.py  # Database setup and session management
│   └── models.py      # SQLAlchemy models
├── frontend/          # React frontend application
│   ├── src/
│   │   ├── api/       # API client and types
│   │   ├── components/# React components
│   │   ├── pages/     # Page components
│   │   └── styles/    # CSS styles
│   ├── package.json
│   └── vite.config.ts
├── middleware/         # FastAPI middleware
│   ├── error_handler.py
│   ├── logging.py
│   └── rate_limit.py
├── services/          # Business logic services
│   ├── document_ai_service.py
│   ├── fraud_detection_service.py
│   ├── storage_service.py
│   ├── validation_service.py
│   └── webhook_service.py
├── tasks/             # Celery tasks
│   ├── celery_app.py
│   └── process_invoice.py
├── main.py            # FastAPI application entry point
├── config.py          # Configuration management
├── schemas.py         # Pydantic schemas
├── requirements.txt   # Python dependencies
├── docker-compose.yml # Docker services configuration
└── README.md          # This file
```

## 🐛 Troubleshooting

### Port 8000 Already in Use

**Windows:**
```powershell
# Quick fix script (if available)
python kill_port_8000.py

# Or manually find and kill the process
netstat -ano | findstr :8000
taskkill /PID <PID> /F
```

**macOS/Linux:**
```bash
# Find process using port 8000
lsof -ti:8000

# Kill the process
kill -9 $(lsof -ti:8000)
```

### Invoices Stuck in "Queued" Status

**This means the Celery worker is not running!**

1. Check if worker is running:
   ```bash
   # Windows
   python check_celery.py
   
   # Or check processes manually
   tasklist | findstr celery
   ```

2. Start the Celery worker (see Step 6, Terminal 2)

3. Verify Redis is accessible:
   ```bash
   docker-compose ps
   # Should show verifai_redis as running
   ```

### Database Connection Errors

1. **Check Docker containers:**
   ```bash
   docker-compose ps
   ```

2. **Verify PostgreSQL is running:**
   ```bash
   docker-compose logs postgres
   ```

3. **Check connection string in `.env`:**
   - Ensure `DATABASE_URL` matches docker-compose port (5433)
   - Format: `postgresql://postgres:postgres@localhost:5433/verifai`

### Redis Connection Errors

1. **Check Redis container:**
   ```bash
   docker-compose ps redis
   ```

2. **Test Redis connection:**
   ```bash
   docker exec -it verifai_redis redis-cli ping
   # Should return: PONG
   ```

3. **Verify `REDIS_URL` in `.env`:**
   - Should be: `redis://localhost:6379/0`

### Document AI Errors

1. **Verify GCP credentials:**
   - Check `GOOGLE_APPLICATION_CREDENTIALS` path in `.env`
   - Ensure service account key file exists
   - Verify the service account has Document AI permissions

2. **Check processor ID:**
   - Ensure `DOCUMENT_AI_PROCESSOR_ID` is correct
   - Verify processor exists in your GCP project

3. **Enable Document AI API:**
   ```bash
   gcloud services enable documentai.googleapis.com
   ```

### Frontend Build Errors

1. **Clear node_modules and reinstall:**
   ```bash
   cd frontend
   rm -rf node_modules package-lock.json
   npm install
   ```

2. **Check Node.js version:**
   ```bash
   node --version  # Should be 18+
   ```

3. **Clear Vite cache:**
   ```bash
   rm -rf frontend/node_modules/.vite
   ```

### Import Errors in Python

1. **Ensure virtual environment is activated:**
   ```bash
   # Windows
   .\venv\Scripts\Activate.ps1
   
   # macOS/Linux
   source venv/bin/activate
   ```

2. **Reinstall dependencies:**
   ```bash
   pip install -r requirements.txt --force-reinstall
   ```

## 🔧 Development

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=.
```

### Code Formatting

```bash
# Format Python code
black .

# Check formatting
black --check .
```

### Building Frontend for Production

```bash
cd frontend
npm run build
```

The built files will be in `frontend/dist/`. The FastAPI server automatically serves these files when running in production mode.

## 📚 API Documentation

Once the server is running, visit:

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc
- **Health Check:** http://localhost:8000/health

## 🔐 Security Notes

- **Never commit `.env` file** - It contains sensitive credentials
- **Use strong secrets** - Generate random strings for `SECRET_KEY` and `JWT_SECRET_KEY`
- **Rotate API keys** - Regularly update your API keys
- **Secure GCP credentials** - Keep service account keys private
- **Use HTTPS in production** - Never expose the API over HTTP in production

## 📝 Environment Variables Reference

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `DATABASE_URL` | PostgreSQL connection string | Yes | - |
| `REDIS_URL` | Redis connection string | Yes | - |
| `GOOGLE_CLOUD_PROJECT_ID` | GCP project ID | Yes | - |
| `DOCUMENT_AI_PROCESSOR_ID` | Document AI processor ID | Yes | - |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to GCP service account key | Yes | - |
| `STORAGE_TYPE` | Storage backend (`s3` or `local`) | Yes | `s3` |
| `AWS_ACCESS_KEY_ID` | AWS access key (if using S3) | Conditional | - |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key (if using S3) | Conditional | - |
| `SECRET_KEY` | Application secret key | Yes | - |
| `JWT_SECRET_KEY` | JWT signing key | Yes | - |

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add some amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License.

## 🆘 Support

For issues and questions:
- **GitHub Issues:** [Create an issue](https://github.com/Lochan9/verifai/issues)
- **Documentation:** See `scope.txt` for architecture details

## 🎯 Next Steps

After setting up:

1. **Upload your first invoice** using the API or web dashboard
2. **Explore the dashboard** at http://localhost:5173
3. **Set up webhooks** for real-time notifications
4. **Configure fraud detection** thresholds
5. **Review API documentation** at http://localhost:8000/docs

---

**Happy coding! 🚀**
