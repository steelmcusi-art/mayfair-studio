
import os
import sqlite3
import uuid

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key")

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "database", "mayfair.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

SERVICES = [
    "Acrylic Nails",
    "Blowouts",
    "Box Braids",
    "Braids",
    "Dreadlocks",
    "Eyebrow Beautification",
    "Eyelash Extensions",
    "Hair Extensions",
    "Pedicure",
    "Barbering"
]


def get_db():
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)

    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                description TEXT DEFAULT ''
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS service_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                service_id INTEGER NOT NULL,
                image_filename TEXT NOT NULL,
                caption TEXT DEFAULT '',
                FOREIGN KEY(service_id) REFERENCES services(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                service_id INTEGER NOT NULL,
                booking_date TEXT NOT NULL,
                booking_time TEXT NOT NULL,
                notes TEXT DEFAULT '',
                status TEXT DEFAULT 'Pending',
                FOREIGN KEY(service_id) REFERENCES services(id)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_name TEXT NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT NOT NULL,
                approved INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        for service in SERVICES:
            db.execute(
                "INSERT OR IGNORE INTO services (name) VALUES (?)",
                (service,)
            )

        db.commit()


@app.route("/")
def home():
    with get_db() as db:
        services = db.execute(
            "SELECT * FROM services ORDER BY id"
        ).fetchall()

    return render_template("index.html", services=services)


@app.route("/services/<int:service_id>")
def service_gallery(service_id):
    with get_db() as db:
        service = db.execute(
            "SELECT * FROM services WHERE id = ?",
            (service_id,)
        ).fetchone()

        if service is None:
            return "Service not found", 404

        images = db.execute(
            "SELECT * FROM service_images WHERE service_id = ? ORDER BY id DESC",
            (service_id,)
        ).fetchall()

    return render_template(
        "services/gallery.html",
        service=service,
        images=images
    )

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        with get_db() as db:
            admin = db.execute(
                "SELECT * FROM admins WHERE username = ?",
                (username,)
            ).fetchone()

        if admin and check_password_hash(admin["password"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            return redirect(url_for("admin_dashboard"))

        flash("Incorrect username or password.")

    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with get_db() as db:
        services = db.execute(
            "SELECT * FROM services ORDER BY id"
        ).fetchall()

        images = db.execute(
            "SELECT * FROM service_images ORDER BY id DESC"
        ).fetchall()

    service_images = {}

    for image in images:
        service_images.setdefault(image["service_id"], []).append(image)

    return render_template(
        "admin/dashboard.html",
        services=services,
        service_images=service_images
    )
@app.route("/admin/services/<int:service_id>/upload", methods=["POST"])
def upload_service_image(service_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    file = request.files.get("image")
    caption = request.form.get("caption", "").strip()

    if not file or not file.filename:
        flash("Please select a picture.")
        return redirect(url_for("admin_dashboard"))

    allowed = {"jpg", "jpeg", "png", "webp"}
    filename = secure_filename(file.filename)

    if "." not in filename:
        flash("Invalid image file.")
        return redirect(url_for("admin_dashboard"))

    extension = filename.rsplit(".", 1)[1].lower()

    if extension not in allowed:
        flash("Only JPG, PNG and WEBP images are allowed.")
        return redirect(url_for("admin_dashboard"))

    with get_db() as db:
        service = db.execute(
            "SELECT id FROM services WHERE id = ?",
            (service_id,)
        ).fetchone()

        if not service:
            return "Service not found", 404

        new_filename = f"{uuid.uuid4().hex}.{extension}"
        file.save(os.path.join(UPLOAD_FOLDER, new_filename))

        db.execute(
            """INSERT INTO service_images
            (service_id, image_filename, caption)
            VALUES (?, ?, ?)""",
            (service_id, new_filename, caption)
        )

        db.commit()

    flash("Picture uploaded successfully!")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/images/<int:image_id>/delete", methods=["POST"])
def delete_service_image(image_id):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with get_db() as db:
        image = db.execute(
            "SELECT * FROM service_images WHERE id = ?",
            (image_id,)
        ).fetchone()

        if image:
            filepath = os.path.join(
                UPLOAD_FOLDER,
                image["image_filename"]
            )

            if os.path.isfile(filepath):
                os.remove(filepath)

            db.execute(
                "DELETE FROM service_images WHERE id = ?",
                (image_id,)
            )

            db.commit()

    flash("Picture deleted.")
    return redirect(url_for("admin_dashboard"))
@app.route("/booking", methods=["GET", "POST"])
def booking():
    with get_db() as db:
        services = db.execute(
            "SELECT * FROM services ORDER BY name"
        ).fetchall()

        if request.method == "POST":
            customer_name = request.form.get("customer_name", "").strip()
            phone = request.form.get("phone", "").strip()
            service_id = request.form.get("service_id", "").strip()
            booking_date = request.form.get("booking_date", "")
            booking_time = request.form.get("booking_time", "")
            notes = request.form.get("notes", "").strip()

            if not all([
                customer_name, phone, service_id,
                booking_date, booking_time
            ]):
                flash("Please complete all required fields.")
                return render_template(
                    "booking.html", services=services
                )

            service = db.execute(
                "SELECT id FROM services WHERE id = ?",
                (service_id,)
            ).fetchone()

            if not service:
                flash("Please select a valid service.")
                return render_template(
                    "booking.html", services=services
                )

            from datetime import date, datetime

            try:
                selected_date = date.fromisoformat(booking_date)
                datetime.strptime(booking_time, "%H:%M")
            except ValueError:
                flash("Please enter a valid date and time.")
                return render_template(
                    "booking.html", services=services
                )

            if selected_date < date.today():
                flash("Please choose today or a future date.")
                return render_template(
                    "booking.html", services=services
                )

            db.execute(
                """INSERT INTO bookings
                (customer_name, phone, service_id,
                 booking_date, booking_time, notes)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    customer_name, phone, service_id,
                    booking_date, booking_time, notes
                )
            )
            db.commit()

            flash("Your booking request has been submitted!")
            return redirect(url_for("booking"))

    return render_template("booking.html", services=services)
@app.route("/admin/bookings")
def admin_bookings():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with get_db() as db:
        bookings = db.execute("""
            SELECT bookings.*, services.name AS service_name
            FROM bookings
            JOIN services ON bookings.service_id = services.id
            ORDER BY bookings.id DESC
        """).fetchall()

    return render_template(
        "admin/bookings.html",
        bookings=bookings
    )


@app.route("/admin/bookings/<int:booking_id>/<action>", methods=["POST"])
def update_booking(booking_id, action):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    statuses = {
        "confirm": "Confirmed",
        "reject": "Rejected",
        "complete": "Completed"
    }

    if action not in statuses:
        return "Invalid action", 400

    with get_db() as db:
        db.execute(
            "UPDATE bookings SET status = ? WHERE id = ?",
            (statuses[action], booking_id)
        )
        db.commit()

    flash("Booking updated successfully.")
    return redirect(url_for("admin_bookings"))
@app.route("/reviews", methods=["GET", "POST"])
def reviews():
    if request.method == "POST":
        name = request.form.get("customer_name", "").strip()
        rating = request.form.get("rating", "").strip()
        comment = request.form.get("comment", "").strip()

        if not name or not comment or not rating:
            flash("Please complete all review fields.")
        elif not rating.isdigit() or not 1 <= int(rating) <= 5:
            flash("Please select a rating from 1 to 5.")
        else:
            with get_db() as db:
                db.execute("""
                    INSERT INTO reviews
                    (customer_name, rating, comment)
                    VALUES (?, ?, ?)
                """, (name, int(rating), comment))
                db.commit()

            flash("Thank you! Your review is awaiting approval.")

        return redirect(url_for("reviews"))

    with get_db() as db:
        approved_reviews = db.execute("""
            SELECT * FROM reviews
            WHERE approved = 1
            ORDER BY created_at DESC
        """).fetchall()
    return render_template("reviews.html", reviews=approved_reviews)
@app.route("/admin/reviews")
def admin_reviews():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    with get_db() as db:
        reviews = db.execute("""
            SELECT * FROM reviews
            ORDER BY created_at DESC
        """).fetchall()

    return render_template(
        "admin/reviews.html",
        reviews=reviews
    )


@app.route("/admin/reviews/<int:review_id>/<action>", methods=["POST"])
def manage_review(review_id, action):
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if action not in ["approve", "delete"]:
        return "Invalid action", 400

    with get_db() as db:
        if action == "approve":
            db.execute(
                "UPDATE reviews SET approved = 1 WHERE id = ?",
                (review_id,)
            )
            flash("Review approved.")
        else:
            db.execute(
                "DELETE FROM reviews WHERE id = ?",
                (review_id,)
            )
            flash("Review deleted.")

        db.commit()

    return redirect(url_for("admin_reviews"))
@app.route("/health")
def health():
    return {"status": "Mayfair Studio is running"}


init_db()

admin_username = os.environ.get("ADMIN_USERNAME")
admin_password = os.environ.get("ADMIN_PASSWORD")

if admin_username and admin_password:
    with get_db() as db:
        existing = db.execute(
            "SELECT id FROM admins WHERE username = ?",
            (admin_username,)
        ).fetchone()

        if existing is None:
            db.execute(
                "INSERT INTO admins (username, password) VALUES (?, ?)",
                (admin_username, generate_password_hash(admin_password))
            )
            db.commit()
if __name__ == "__main__":
    app.run(debug=True)
