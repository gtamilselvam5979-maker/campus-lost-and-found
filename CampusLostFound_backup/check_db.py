import sqlite3

conn = sqlite3.connect("campus.db")
cursor = conn.cursor()

cursor.execute("SELECT name FROM sqlite_master")

tables = cursor.fetchall()

print("DATABASE TABLES:")

for table in tables:
    print(table[0])

conn.close()