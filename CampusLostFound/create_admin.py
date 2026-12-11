
from getpass import getpass
from werkzeug.security import generate_password_hash
from database import get_db_connection


print("===== CREATE ADMIN ACCOUNT =====")

name = input("Enter Admin Name: ").strip()
email = input("Enter Admin Email: ").strip().lower()
password = getpass("Enter Admin Password: ")
confirm_password = getpass("Confirm Admin Password: ")

if not name or not email:
    print("Name and email are required.")

elif len(password) < 8:
    print("Password must contain at least 8 characters.")

elif password != confirm_password:
    print("Passwords do not match.")

else:
    conn = get_db_connection()

    existing_user = conn.execute(
        "SELECT id FROM users WHERE email = ?",
        (email,)
    ).fetchone()

    if existing_user:
        print("This email already exists. Choose another email.")

    else:
        hashed_password = generate_password_hash(password)

        conn.execute("""
            INSERT INTO users (name, email, password, role)
            VALUES (?, ?, ?, 'admin')
        """, (name, email, hashed_password))

        conn.commit()
        print("Admin Account Created Successfully!")

    conn.close()
