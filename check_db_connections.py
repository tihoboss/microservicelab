
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent

services = {
    "artist-service": "artist_db",
    "resource-service": "resource_db",
    "schedule-service": "schedule_db",
    "assignment-service": "assignment_db",
}

for service, database in services.items():
    env_path = ROOT / "services" / service / ".env"

    print(f"\nChecking {database}...")

    load_dotenv(env_path, override=True)
    url = os.getenv("DATABASE_URL")

    if not url:
        print("ERROR: DATABASE_URL not found")
        continue

    engine = create_engine(
        url,
        connect_args={"connect_timeout": 5}
    )

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        print(f"OK: {database} connected!")
    except Exception as error:
        print(f"FAILED: {type(error).__name__}: {error}")
    finally:
        engine.dispose()

print("\nDatabase check finished.")
