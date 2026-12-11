import hashlib
import secrets
import qrcode
import os
import uuid
from html import escape

from flask import (
    Flask, render_template, request, session,
    redirect, url_for, send_from_directory, flash
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from database import create_tables, get_db_connection

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-local-development-secret")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(app.root_path, "uploads")
QR_FOLDER = os.path.join(app.root_path, "qr_codes")
os.makedirs(QR_FOLDER, exist_ok=True)
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


create_tables()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def login_required():
    return "user_id" in session


def admin_required():
    return login_required() and session.get("role") == "admin"


def add_notification(user_id, title, message):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO notifications (user_id, title, message) VALUES (?, ?, ?)",
        (user_id, title, message)
    )
    conn.commit()
    conn.close()


@app.context_processor
def inject_unread_notifications():
    if not login_required():
        return {"unread_notification_count": 0}
    conn = get_db_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
        (session["user_id"],)
    ).fetchone()[0]
    conn.close()
    return {"unread_notification_count": count}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash("Enter your name, email and a password with at least 8 characters.", "error")
            return redirect(url_for("register"))

        conn = get_db_connection()
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            conn.close()
            flash("This email is already registered.", "error")
            return redirect(url_for("register"))

        conn.execute(
            "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, 'student')",
            (name, email, generate_password_hash(password))
        )
        conn.commit()
        conn.close()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["user_name"] = user["name"]
            session["role"] = user["role"]
            flash(f"Welcome, {user['name']}!", "success")
            return redirect(url_for("admin_dashboard" if user["role"] == "admin" else "dashboard"))

        flash("Invalid email or password.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    conn = get_db_connection()
    my_items = conn.execute(
        "SELECT COUNT(*) FROM items WHERE user_id = ?", (session["user_id"],)
    ).fetchone()[0]
    my_claims = conn.execute(
        "SELECT COUNT(*) FROM claims WHERE claimant_id = ?", (session["user_id"],)
    ).fetchone()[0]
    conn.close()
    return render_template("dashboard.html", my_items=my_items, my_claims=my_claims)


@app.route("/report-item")
def report_item():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))
    return render_template("item_form.html")


@app.route("/add-item", methods=["POST"])
def add_item():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    item_name = request.form.get("item_name", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category", "").strip()
    item_type = request.form.get("item_type", "").strip()
    location = request.form.get("location", "").strip()
    item_date = request.form.get("item_date", "").strip()

    if not all([item_name, description, category, item_type, location, item_date]):
        flash("Please complete all required fields.", "error")
        return redirect(url_for("report_item"))
    if item_type not in ["Lost", "Found"]:
        flash("Invalid item type.", "error")
        return redirect(url_for("report_item"))

    image_filename = None
    photo = request.files.get("photo")
    if photo and photo.filename:
        if not allowed_file(photo.filename):
            flash("Only JPG, JPEG, PNG and WEBP images are allowed.", "error")
            return redirect(url_for("report_item"))
        safe_name = secure_filename(photo.filename)
        extension = safe_name.rsplit(".", 1)[1].lower()
        image_filename = f"{uuid.uuid4().hex}.{extension}"
        photo.save(os.path.join(UPLOAD_FOLDER, image_filename))

    conn = get_db_connection()
    conn.execute("""
        INSERT INTO items
        (user_id, item_name, description, category, item_type, location, item_date, image_filename)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (session["user_id"], item_name, description, category, item_type,
          location, item_date, image_filename))
    conn.commit()
    conn.close()

    flash("Your item report was submitted.", "success")
    return redirect(url_for("items"))


@app.route("/items")
def items():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    search = request.args.get("search", "").strip()
    item_type = request.args.get("type", "").strip()
    category = request.args.get("category", "").strip()
    location = request.args.get("location", "").strip()
    date_from = request.args.get("date_from", "").strip()
    date_to = request.args.get("date_to", "").strip()

    query = "SELECT * FROM items WHERE status = 'active'"
    params = []

    if search:
        query += " AND (item_name LIKE ? OR description LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if item_type in ["Lost", "Found"]:
        query += " AND item_type = ?"
        params.append(item_type)
    if category:
        query += " AND category = ?"
        params.append(category)
    if location:
        query += " AND location LIKE ?"
        params.append(f"%{location}%")
    if date_from:
        query += " AND item_date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND item_date <= ?"
        params.append(date_to)

    query += " ORDER BY id DESC"

    conn = get_db_connection()
    found_items = conn.execute(query, params).fetchall()
    conn.close()

    return render_template(
        "items.html",
        items=found_items,
        filters={
            "search": search, "type": item_type, "category": category,
            "location": location, "date_from": date_from, "date_to": date_to
        }
    )


@app.route("/uploads/<filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)
@app.route("/image-matching", methods=["GET", "POST"])
def image_matching():
    if not login_required():
        return redirect(url_for("login"))

    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    matches = None

    if request.method == "POST":
        photo = request.files.get("photo")

        if not photo or not photo.filename:
            flash("Please select an image.", "error")
            return redirect(url_for("image_matching"))

        if not allowed_file(photo.filename):
            flash("Only JPG, JPEG, PNG and WEBP images are allowed.", "error")
            return redirect(url_for("image_matching"))

        temp_filename = f"compare_{uuid.uuid4().hex}.jpg"
        temp_path = os.path.join(UPLOAD_FOLDER, temp_filename)

        try:
            photo.save(temp_path)

            conn = get_db_connection()
            items_with_images = conn.execute("""
                SELECT id, item_name, item_type, location, image_filename
                FROM items
                WHERE status = 'active'
                AND image_filename IS NOT NULL
                AND user_id != ?
                ORDER BY id DESC
            """, (session["user_id"],)).fetchall()
            conn.close()

            matches = []

            for item in items_with_images:
                existing_path = os.path.join(
                    UPLOAD_FOLDER, item["image_filename"]
                )

                if not os.path.isfile(existing_path):
                    continue

                try:
                    score = compare_images(temp_path, existing_path)

                    if score >= 65:
                        result = dict(item)
                        result["similarity"] = score
                        matches.append(result)

                except (ValueError, OSError):
                    continue

            matches.sort(
                key=lambda item: item["similarity"],
                reverse=True
            )

        except Exception as error:
            print("IMAGE MATCHING ERROR:", repr(error))

            import traceback
            traceback.print_exc()

            flash("Unable to compare this image. Please try another image.", "error")
            matches = None
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    return render_template("image_matches.html", matches=matches)


@app.route("/claim/<int:item_id>", methods=["GET", "POST"])
def claim_item(item_id):
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    conn = get_db_connection()
    item = conn.execute("""
        SELECT * FROM items
        WHERE id = ? AND status = 'active' AND item_type = 'Found'
    """, (item_id,)).fetchone()

    if not item:
        conn.close()
        flash("This item is not available for claiming.", "error")
        return redirect(url_for("items"))
    if item["user_id"] == session["user_id"]:
        conn.close()
        flash("You cannot claim your own item.", "error")
        return redirect(url_for("items"))

    if request.method == "POST":
        message = request.form.get("message", "").strip()
        if not message:
            conn.close()
            flash("Please enter a claim message.", "error")
            return redirect(url_for("claim_item", item_id=item_id))
        try:
            conn.execute(
                "INSERT INTO claims (item_id, claimant_id, message) VALUES (?, ?, ?)",
                (item_id, session["user_id"], message)
            )
            conn.commit()
            owner_id = item["user_id"]
            conn.close()
            add_notification(
                owner_id, "New claim request",
                f"{session['user_name']} submitted a claim for '{item['item_name']}'."
            )
            flash("Claim request submitted. The item owner has been notified.", "success")
            return redirect(url_for("my_claims"))
        except Exception:
            conn.close()
            flash("You have already submitted a claim for this item.", "error")
            return redirect(url_for("items"))

    conn.close()
    return render_template("claim_form.html", item=item)


@app.route("/my-claims")
def my_claims():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    conn = get_db_connection()
    claims = conn.execute("""
        SELECT claims.*, items.item_name, items.location
        FROM claims JOIN items ON claims.item_id = items.id
        WHERE claims.claimant_id = ?
        ORDER BY claims.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("my_claims.html", claims=claims)


@app.route("/claim-requests")
def claim_requests():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    conn = get_db_connection()
    claims = conn.execute("""
        SELECT claims.*, items.item_name, users.name AS claimant_name,
               users.email AS claimant_email
        FROM claims
        JOIN items ON claims.item_id = items.id
        JOIN users ON claims.claimant_id = users.id
        WHERE items.user_id = ?
        ORDER BY claims.id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("claim_requests.html", claims=claims)


@app.route("/claim/<int:claim_id>/decision", methods=["POST"])
def claim_decision(claim_id):
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    decision = request.form.get("decision")
    if decision not in ["Approved", "Rejected"]:
        return "Invalid decision.", 400

    conn = get_db_connection()
    claim = conn.execute("""
        SELECT claims.id, claims.item_id, claims.claimant_id, claims.status,
               claims.message, items.user_id, items.status AS item_status,
               items.item_name
        FROM claims JOIN items ON claims.item_id = items.id
        WHERE claims.id = ?
    """, (claim_id,)).fetchone()

    if not claim:
        conn.close()
        return "Claim request not found.", 404
    if claim["user_id"] != session["user_id"]:
        conn.close()
        return "You are not allowed to manage this request.", 403
    if claim["status"] != "Pending" or claim["item_status"] != "active":
        conn.close()
        flash("This request was already processed or the item is unavailable.", "error")
        return redirect(url_for("claim_requests"))

    if decision == "Approved":
        conn.execute("UPDATE claims SET status = 'Approved' WHERE id = ?", (claim_id,))
        
    if decision == "Approved":
        # Generate a unique one-time QR token
        qr_token = secrets.token_urlsafe(32)

        # Store only the SHA-256 hash in the database
        token_hash = hashlib.sha256(
            qr_token.encode("utf-8")
        ).hexdigest()

        qr_image = qrcode.make(qr_token)
        qr_image_path = os.path.join(
            QR_FOLDER, f"claim_{claim_id}.png"
        )
        qr_image.save(qr_image_path)

        conn.execute("""
            UPDATE claims
            SET status = 'Approved',
                qr_token_hash = ?,
                qr_verified = 0,
                verified_at = NULL,
                verified_by = NULL
            WHERE id = ?
        """, (token_hash, claim_id))

        conn.execute(
            "UPDATE items SET status = 'claimed' WHERE id = ?",
            (claim["item_id"],)
        )

        conn.execute("""
            UPDATE claims SET status = 'Rejected'
            WHERE item_id = ? AND id != ? AND status = 'Pending'
        """, (claim["item_id"], claim_id))

        conn.execute("UPDATE items SET status = 'claimed' WHERE id = ?", (claim["item_id"],))
        conn.execute("""
            UPDATE claims SET status = 'Rejected'
            WHERE item_id = ? AND id != ? AND status = 'Pending'
        """, (claim["item_id"], claim_id))
    else:
        conn.execute("UPDATE claims SET status = 'Rejected' WHERE id = ?", (claim_id,))

    conn.commit()
    conn.close()

    add_notification(
        claim["claimant_id"], f"Claim {decision.lower()}",
        f"Your claim for '{claim['item_name']}' was {decision.lower()}."
    )

    if decision == "Approved":
        conn = get_db_connection()
        other_claimants = conn.execute("""
            SELECT claimant_id FROM claims
            WHERE item_id = ? AND id != ? AND status = 'Rejected'
        """, (claim["item_id"], claim_id)).fetchall()
        conn.close()
        for other in other_claimants:
            add_notification(
                other["claimant_id"], "Claim update",
                f"The item '{claim['item_name']}' has been claimed by another student."
            )

    flash(f"Claim {decision.lower()} successfully.", "success")
    return redirect(url_for("claim_requests"))


@app.route("/profile", methods=["GET", "POST"])
def profile():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    conn = get_db_connection()
    user = conn.execute(
        "SELECT id, name, email FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            conn.close()
            flash("Name cannot be empty.", "error")
            return redirect(url_for("profile"))
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (name, session["user_id"]))
        conn.commit()
        session["user_name"] = name
        conn.close()
        flash("Profile updated successfully.", "success")
        return redirect(url_for("profile"))

    conn.close()
    return render_template("profile.html", user=user)


@app.route("/notifications")
def notifications():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    rows = conn.execute("""
        SELECT * FROM notifications
        WHERE user_id = ?
        ORDER BY id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("notifications.html", notifications=rows)


@app.route("/notifications/read/<int:notification_id>", methods=["POST"])
def mark_notification_read(notification_id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute("""
        UPDATE notifications SET is_read = 1
        WHERE id = ? AND user_id = ?
    """, (notification_id, session["user_id"]))
    conn.commit()
    conn.close()
    return redirect(url_for("notifications"))


@app.route("/notifications/read-all", methods=["POST"])
def mark_all_notifications_read():
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    conn.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = ?",
        (session["user_id"],)
    )
    conn.commit()
    conn.close()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("notifications"))


@app.route("/feedback", methods=["GET", "POST"])
def feedback():
    if not login_required():
        return redirect(url_for("login"))
    if session.get("role") == "admin":
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        try:
            rating = int(request.form.get("rating", "0"))
        except ValueError:
            rating = 0
        message = request.form.get("message", "").strip()

        if rating not in range(1, 6) or not message:
            flash("Choose a rating from 1 to 5 and enter feedback.", "error")
            return redirect(url_for("feedback"))

        conn = get_db_connection()
        conn.execute(
            "INSERT INTO feedback (user_id, rating, message) VALUES (?, ?, ?)",
            (session["user_id"], rating, message)
        )
        conn.commit()
        conn.close()
        flash("Thank you for your feedback.", "success")
        return redirect(url_for("feedback"))

    conn = get_db_connection()
    my_feedback = conn.execute("""
        SELECT * FROM feedback WHERE user_id = ? ORDER BY id DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("feedback.html", feedback_rows=my_feedback)


@app.route("/admin")
def admin_dashboard():
    if not login_required():
        return redirect(url_for("login"))
    if not admin_required():
        return "Access denied. Admin only.", 403

    conn = get_db_connection()

    total_users = conn.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0]
    total_items = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    active_items = conn.execute("SELECT COUNT(*) FROM items WHERE status='active'").fetchone()[0]
    lost_items = conn.execute("SELECT COUNT(*) FROM items WHERE item_type='Lost'").fetchone()[0]
    found_items = conn.execute("SELECT COUNT(*) FROM items WHERE item_type='Found'").fetchone()[0]
    total_claims = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    pending_claims = conn.execute("SELECT COUNT(*) FROM claims WHERE status='Pending'").fetchone()[0]

    users = conn.execute("""
        SELECT id, name, email FROM users
        WHERE role='student' ORDER BY id DESC
    """).fetchall()

    items_rows = conn.execute("""
        SELECT items.*, users.name AS owner_name
        FROM items JOIN users ON items.user_id=users.id
        ORDER BY items.id DESC
    """).fetchall()

    claims = conn.execute("""
        SELECT claims.*, items.item_name, users.name AS claimant_name
        FROM claims
        JOIN items ON claims.item_id=items.id
        JOIN users ON claims.claimant_id=users.id
        ORDER BY claims.id DESC
    """).fetchall()

    feedback_rows = conn.execute("""
        SELECT feedback.*, users.name AS student_name
        FROM feedback JOIN users ON feedback.user_id=users.id
        ORDER BY feedback.id DESC
    """).fetchall()

    average_rating = conn.execute(
        "SELECT AVG(rating) FROM feedback"
    ).fetchone()[0] or 0

    conn.close()

    return render_template(
        "admin_dashboard.html",
        admin_name=session["user_name"],
        total_users=total_users,
        total_items=total_items,
        active_items=active_items,
        lost_items=lost_items,
        found_items=found_items,
        total_claims=total_claims,
        pending_claims=pending_claims,
        users=users,
        items=items_rows,
        claims=claims,
        feedback_rows=feedback_rows,
        average_rating=round(average_rating, 1)
    )


@app.route("/admin/item/<int:item_id>/deactivate", methods=["POST"])
def deactivate_item(item_id):
    if not login_required():
        return redirect(url_for("login"))
    if not admin_required():
        return "Access denied. Admin only.", 403

    conn = get_db_connection()
    conn.execute("UPDATE items SET status='inactive' WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    flash("Item deactivated.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/item/<int:item_id>/activate", methods=["POST"])
def activate_item(item_id):
    if not login_required():
        return redirect(url_for("login"))
    if not admin_required():
        return "Access denied. Admin only.", 403

    conn = get_db_connection()
    conn.execute("UPDATE items SET status='active' WHERE id=?", (item_id,))
    conn.commit()
    conn.close()
    flash("Item activated.", "success")
    return redirect(url_for("admin_dashboard"))

def is_authorized_verifier():
    """Check the current database role, not just the session role."""
    if not login_required():
        return False

    conn = get_db_connection()
    user = conn.execute(
        "SELECT role FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()
    conn.close()

    return bool(user and user["role"] in ("admin", "staff"))


@app.route("/claim/<int:claim_id>/qr")
def claim_qr(claim_id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    claim = conn.execute("""
        SELECT id, claimant_id, status, qr_token_hash, qr_verified
        FROM claims WHERE id = ?
    """, (claim_id,)).fetchone()
    conn.close()

    if not claim:
        return "Claim not found.", 404

    if (claim["claimant_id"] != session["user_id"]
            and not is_authorized_verifier()):
        return "Access denied.", 403

    if claim["status"] != "Approved" or not claim["qr_token_hash"]:
        return "QR is not available for this claim.", 400

    if claim["qr_verified"]:
        return "This claim has already been verified.", 400

    return render_template("qr_code.html", claim=claim)


@app.route("/claim/<int:claim_id>/qr-image")
def claim_qr_image(claim_id):
    if not login_required():
        return redirect(url_for("login"))

    conn = get_db_connection()
    claim = conn.execute("""
        SELECT claimant_id, status, qr_token_hash, qr_verified
        FROM claims WHERE id = ?
    """, (claim_id,)).fetchone()
    conn.close()

    if not claim:
        return "Claim not found.", 404

    if (claim["claimant_id"] != session["user_id"]
            and not is_authorized_verifier()):
        return "Access denied.", 403

    if claim["status"] != "Approved" or not claim["qr_token_hash"]:
        return "QR unavailable.", 404

    if claim["qr_verified"]:
        return "QR already used.", 410

    filename = f"claim_{claim_id}.png"
    return send_from_directory(QR_FOLDER, filename)


@app.route("/qr-scanner")
def qr_scanner():
    if not login_required():
        return redirect(url_for("login"))

    if not is_authorized_verifier():
        return "Only authorized Admin or Staff can scan QR codes.", 403

    return render_template("qr_scanner.html")


@app.route("/api/verify-qr", methods=["POST"])
def verify_qr():
    if not login_required():
        return {"success": False, "message": "Please login."}, 401

    if not is_authorized_verifier():
        return {"success": False, "message": "Access denied."}, 403

    data = request.get_json(silent=True) or {}
    token = data.get("token", "").strip()

    if not token or len(token) > 200:
        return {"success": False, "message": "Invalid QR token."}, 400

    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    conn = get_db_connection()

    try:
        # Lock the SQLite transaction to prevent simultaneous reuse.
        conn.execute("BEGIN IMMEDIATE")

        claim = conn.execute("""
            SELECT claims.id, claims.item_id, items.item_name
            FROM claims
            JOIN items ON items.id = claims.item_id
            WHERE claims.qr_token_hash = ?
              AND claims.status = 'Approved'
              AND claims.qr_verified = 0
        """, (token_hash,)).fetchone()

        if not claim:
            conn.rollback()
            return {
                "success": False,
                "message": "Invalid, expired or already used QR code."
            }, 400

        conn.execute("""
            UPDATE claims
            SET qr_verified = 1,
                verified_at = CURRENT_TIMESTAMP,
                verified_by = ?
            WHERE id = ? AND qr_verified = 0
        """, (session["user_id"], claim["id"]))

        conn.execute("""
            UPDATE items
            SET status = 'recovered'
            WHERE id = ?
        """, (claim["item_id"],))

        conn.commit()

        item_name = claim["item_name"]
        claimant = conn.execute(
            "SELECT claimant_id FROM claims WHERE id = ?",
            (claim["id"],)
        ).fetchone()

        claimant_id = claimant["claimant_id"]

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    add_notification(
        claimant_id,
        "Item recovered",
        f"Your claim for '{item_name}' has been QR verified."
    )

    return {
        "success": True,
        "message": "QR verification successful!",
        "item": item_name
    }, 200


@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("login"))


@app.errorhandler(413)
def file_too_large(error):
    return "Image is too large. Maximum allowed size is 5 MB.", 413


if __name__ == "__main__":
    app.run(debug=True)
