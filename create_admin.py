from app import app, init_db, get_db
from werkzeug.security import generate_password_hash
import getpass

init_db()

username = input("Admin username: ").strip()
password = getpass.getpass("Admin password: ")

if not username or not password:
    print("Username and password are required.")
    raise SystemExit(1)

with app.app_context():
    with get_db() as db:
        db.execute(
            "INSERT INTO admins (username, password) VALUES (?, ?)",
            (username, generate_password_hash(password))
        )
        db.commit()

print("Admin account created successfully.")
