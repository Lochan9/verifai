#!/usr/bin/env python3
"""
Wait for PostgreSQL to be ready, then initialize the database.
"""
import time
import sys
import psycopg2

def wait_for_postgres(max_attempts=30, delay=2):
    """Wait for PostgreSQL to be ready."""
    print("Waiting for PostgreSQL to be ready...")
    for i in range(max_attempts):
        try:
            conn = psycopg2.connect(
                host="127.0.0.1",
                port=5433,
                user="postgres",
                password="postgres",
                database="postgres",  # Connect to default DB first
                connect_timeout=3
            )
            conn.close()
            print("✓ PostgreSQL is ready!")
            return True
        except psycopg2.OperationalError as e:
            error_msg = str(e)
            if "password authentication failed" in error_msg.lower():
                print(f"\n✗ Password authentication failed!")
                print("  This suggests a local PostgreSQL instance is running, not Docker.")
                print("  Solutions:")
                print("  1. Stop local PostgreSQL: net stop postgresql-x64-XX")
                print("  2. Or change Docker port in docker-compose.yml to 5433")
                print("  3. Or use your local PostgreSQL password")
                return False
            if i < max_attempts - 1:
                if (i + 1) % 5 == 0:  # Print every 5th attempt
                    print(f"  Attempt {i+1}/{max_attempts}: Still waiting...")
                time.sleep(delay)
            else:
                print(f"\n✗ PostgreSQL not ready after {max_attempts} attempts")
                print("  Run: python check_postgres.py for diagnostics")
                return False
        except Exception as e:
            if i < max_attempts - 1:
                if (i + 1) % 5 == 0:
                    print(f"  Attempt {i+1}/{max_attempts}: Error - {e}")
                time.sleep(delay)
            else:
                print(f"\n✗ Error: {e}")
                return False
    return False

if __name__ == "__main__":
    if not wait_for_postgres():
        sys.exit(1)
    
    print("\nInitializing database...")
    from database.connection import init_db
    init_db()
    print("✓ Database initialized successfully!")
