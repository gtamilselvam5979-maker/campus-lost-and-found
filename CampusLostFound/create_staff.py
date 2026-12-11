
from database import get_db_connection

email = input("Enter registered staff email: ").strip().lower()

conn = get_db_connection()

staff = conn.execute(
    "SELECT id, name FROM users WHERE email = ?",
    (email,)
).fetchone()

if staff:
    conn.execute(
        "UPDATE users SET role = 'staff' WHERE id = ?",
        (staff["id"],)
    )
    conn.commit()
    print("Staff authorized:", staff["name"])
else:
    print("User not found. Register the staff account first.")

conn.close()
