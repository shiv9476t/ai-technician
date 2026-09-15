"""
One-time migration: rename Document.role values to the new terminology.
  worksheet        → lab_script
  manual           → equipment_manual

Safe to re-run: uses WHERE clauses scoped to old values only.
Run once before restarting the server after deploying this change.

Usage:
  cd backend
  python scripts/migrate_roles.py
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instance", "app.db")


def main():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("UPDATE documents SET role = 'lab_script' WHERE role = 'worksheet'")
    lab_script_count = cur.rowcount

    cur.execute("UPDATE documents SET role = 'equipment_manual' WHERE role = 'manual'")
    equipment_manual_count = cur.rowcount

    conn.commit()
    conn.close()

    print(f"Migrated {lab_script_count} rows: worksheet → lab_script")
    print(f"Migrated {equipment_manual_count} rows: manual → equipment_manual")


if __name__ == "__main__":
    main()
