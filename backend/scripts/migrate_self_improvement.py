"""
One-time migration: rename faq_sets.verification_in_progress to self_improvement_in_progress.

Safe to re-run: if the column was already renamed, SQLite raises an error which is printed
and the script exits cleanly.

Usage:
  cd backend
  python scripts/migrate_self_improvement.py
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance", "app.db")


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute(
            "ALTER TABLE faq_sets RENAME COLUMN verification_in_progress TO self_improvement_in_progress"
        )
        conn.commit()
        print("Renamed faq_sets.verification_in_progress → self_improvement_in_progress")
    except Exception as e:
        print(f"Migration failed (already applied?): {e}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
