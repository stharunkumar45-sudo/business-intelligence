import getpass
import secrets
from werkzeug.security import generate_password_hash

print("===== ADMIN ACCOUNT SETUP =====")

username = input("Enter admin username: ").strip()
password = getpass.getpass("Create admin password: ")
confirm_password = getpass.getpass("Confirm admin password: ")

if not username:
    print("Username cannot be empty.")
elif len(password) < 8:
    print("Password must contain at least 8 characters.")
elif password != confirm_password:
    print("Passwords do not match.")
else:
    password_hash = generate_password_hash(password)
    secret_key = secrets.token_hex(32)

    print("\n===== ADD THESE LINES TO YOUR .env FILE =====")
    print(f"ADMIN_USERNAME={username}")
    print(f"ADMIN_PASSWORD_HASH={password_hash}")
    print(f"FLASK_SECRET_KEY={secret_key}")
    print("\nAdmin credentials generated successfully!")