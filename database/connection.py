# database/connection.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from typing import Generator
import os

# Database URL from environment
# Use 127.0.0.1 instead of localhost to force IPv4 (avoids IPv6 issues)
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@127.0.0.1:5433/verifai"
)

# Create engine
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # Verify connections before using
    pool_size=10,  # Connection pool size
    max_overflow=20,  # Max overflow connections
    echo=False  # Set to True for SQL logging during development
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db() -> Generator[Session, None, None]:
    """
    Dependency for FastAPI routes to get database session.
    
    Usage:
        @app.get("/invoices")
        def list_invoices(db: Session = Depends(get_db)):
            return db.query(Invoice).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@contextmanager
def get_db_context():
    """
    Context manager for database sessions in background tasks.
    
    Usage:
        with get_db_context() as db:
            invoice = db.query(Invoice).filter_by(id=invoice_id).first()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """
    Initialize database tables.
    Call this on application startup or use Alembic migrations in production.
    """
    from database.models import Base
    Base.metadata.create_all(bind=engine)
    # Ensure users table exists (required for auth signup)
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM users LIMIT 1"))
    except Exception as e:
        raise RuntimeError(
            "Database table 'users' missing or inaccessible. "
            "Ensure all models are loaded and create_all ran. Error: %s" % e
        ) from e
    print("OK Database tables created")

if __name__ == "__main__":
    # For testing connection
    init_db()
    print(f"OK Connected to database: {DATABASE_URL}")