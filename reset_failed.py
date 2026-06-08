import sqlite3
conn = sqlite3.connect("pipeline_state.db")
r = conn.execute("UPDATE discovered_companies SET status='pending' WHERE status='failed'")
conn.commit()
print(f"Reset {r.rowcount} failed companies to pending")
conn.close()
