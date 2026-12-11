
import sqlite3

DB_NAME = "campus.db"


def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _add_column_if_missing(conn, table, column, definition):
    columns = [
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table})")
    ]

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def create_tables():
    conn = get_db_connection()

    # USERS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student'
        )
    """)

    # ITEMS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            item_type TEXT NOT NULL,
            location TEXT NOT NULL,
            item_date TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            image_filename TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # SAFE ITEMS MIGRATIONS
    _add_column_if_missing(
        conn, "items", "image_filename", "TEXT"
    )
    _add_column_if_missing(
        conn, "items", "status", "TEXT DEFAULT 'active'"
    )

    # QR CODE FEATURE
    _add_column_if_missing(
        conn, "items", "qr_token", "TEXT"
    )

    # CAMPUS MAP FEATURE
    _add_column_if_missing(
        conn, "items", "latitude", "REAL"
    )
    _add_column_if_missing(
        conn, "items", "longitude", "REAL"
    )

    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS idx_items_qr_token
        ON items(qr_token)
    """)

    # CLAIMS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL,
            claimant_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (item_id) REFERENCES items(id),
            FOREIGN KEY (claimant_id) REFERENCES users(id),
            UNIQUE(item_id, claimant_id)
        )
    """)

    # NOTIFICATIONS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # FEEDBACK TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            message TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # STUDENT CHAT FEATURE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            item_id INTEGER,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (sender_id) REFERENCES users(id),
            FOREIGN KEY (receiver_id) REFERENCES users(id),
            FOREIGN KEY (item_id) REFERENCES items(id)
        )
    """)

    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_messages_conversation
        ON messages(sender_id, receiver_id, created_at)
    """)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    create_tables()
    print("DATABASE UPDATED SUCCESSFULLY")
