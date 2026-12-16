import sqlite3, os, sys
db_path = os.path.join(os.path.dirname(__file__), "reports.db")
conn = sqlite3.connect(db_path)
cursor = conn.execute("PRAGMA table_info(reports)")
existing = {row[1] for row in cursor.fetchall()}
print("Existing columns:", sorted(existing))

migrations = {
    "heart_rate": "ALTER TABLE reports ADD COLUMN heart_rate INTEGER",
    "spo2":       "ALTER TABLE reports ADD COLUMN spo2 INTEGER",
    "urgency":    "ALTER TABLE reports ADD COLUMN urgency VARCHAR(64) NOT NULL DEFAULT 'Routine monitoring'",
}
for col, ddl in migrations.items():
    if col not in existing:
        conn.execute(ddl)
        print(f"Added column: {col}")
    else:
        print(f"Column exists: {col}")
conn.commit()
conn.close()
print("Migration complete.")
