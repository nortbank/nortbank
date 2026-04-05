import re
from functools import wraps
from flask import session, redirect, url_for, flash, current_app
from .db import get_db
from .helpers import create_audit_log, current_timestamp
from .security import hash_password, check_password

def get_user_by_username(username):
    db = get_db()
    return db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()


def get_user_by_id(user_id):
    db = get_db()
    return db.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please login to continue.', 'warning')
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if 'admin_id' not in session:
            flash('Admin login is required.', 'warning')
            return redirect(url_for('admin_login'))
        return view(*args, **kwargs)
    return wrapped_view


def record_login_attempt(username, ip_address, success):
    db = get_db()
    db.execute(
        'INSERT INTO login_attempts (username, ip_address, success, created_at) VALUES (?, ?, ?, ?)',
        (username, ip_address, int(success), current_timestamp())
    )
    db.commit()


def safe_username(username):
    return bool(USERNAME_PATTERN.match(username))
