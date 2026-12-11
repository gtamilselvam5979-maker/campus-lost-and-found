import sqlite3

conn = sqlite3.connect("campus.db")
cursor = conn.cursor()

cursor.execute("SELECT name FROM sqlite_master")

print("DATABASE TABLES:")

for row in cursor.fetchall():
    print("-", row[0])

conn.close()