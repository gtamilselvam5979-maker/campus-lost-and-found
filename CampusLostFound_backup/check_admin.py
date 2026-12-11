
from database import get_db_connection

email = input("Enter your admin email: ").strip().lower()

conn = get_db_connection()

user = conn.execute(
    "SELECT id, name, email, role FROM users WHERE email = ?",
    (email,)
).fetchone()

if user:
    print("Name:", user["name"])
    print("Email:", user["email"])
    print("Current Role:", user["role"])
else:
    print("Account not found.")

conn.close()
