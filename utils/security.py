from werkzeug.security import generate_password_hash, check_password_hash

def hash_password(password):
    """Hash a password using Werkzeug's default method."""
    return generate_password_hash(password)

def check_password(hashed, password):
    """Verify a password against its hash."""
    return check_password_hash(hashed, password)