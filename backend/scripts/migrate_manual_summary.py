"""
One-time migration: add manual_summary column to the documents table.

Safe to re-run: exits cleanly if the column already exists.

Usage:
  cd backend
  python scripts/migrate_manual_summary.py
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance", "app.db")


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("ALTER TABLE documents ADD COLUMN manual_summary TEXT")
        conn.commit()
        print("Added column: documents.manual_summary")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("Column already exists — nothing to do.")
        else:
            raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
