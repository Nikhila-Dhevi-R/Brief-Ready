"""Apply pending BriefReady database migrations.

Usage:
  cd backend
  python migrate.py
"""

from pathlib import Path

from app.database import open_database


DB_PATH = Path(__file__).resolve().parent / 'briefready_auth.sqlite3'


if __name__ == '__main__':
    with open_database(DB_PATH) as conn:
        print('BriefReady database migrations are current.')
