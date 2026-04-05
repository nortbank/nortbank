import os
import sqlite3
from flask import current_app, g
from .helpers import current_timestamp
from .security import hash_password


def get_db():
    if '_database' not in g:
        database_path = current_app.config['DATABASE']
        os.makedirs(os.path.dirname(database_path), exist_ok=True)
        g._database = sqlite3.connect(database_path, detect_types=sqlite3.PARSE_DECLTYPES)
        g._database.row_factory = sqlite3.Row
    return g._database


def close_db(error=None):
    db = g.pop('_database', None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    cursor = db.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            account_number TEXT NOT NULL UNIQUE,
            balance REAL NOT NULL DEFAULT 0,
            reserved_balance REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            is_admin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            txn_id TEXT NOT NULL UNIQUE,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            note TEXT,
            proof_reference TEXT,
            destination_info TEXT,
            admin_note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            approved_by_admin_id INTEGER,
            processed_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_type TEXT NOT NULL,
            actor_id INTEGER,
            action TEXT NOT NULL,
            target_type TEXT,
            target_id INTEGER,
            details TEXT,
            created_at TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS login_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            ip_address TEXT,
            success INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    db.commit()
    seed_admin(db)


def seed_admin(db):
    admin_username = current_app.config['ADMIN_USERNAME']
    admin_password = current_app.config['ADMIN_PASSWORD']
    existing = db.execute('SELECT id FROM users WHERE username = ?', (admin_username,)).fetchone()
    if existing:
        return
    password_hash = hash_password(admin_password)
    now = current_timestamp()
    db.execute(
        '''INSERT INTO users (full_name, username, password_hash, account_number, balance, reserved_balance,
            is_active, is_admin, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
        ('Administrator', admin_username, password_hash, os.urandom(6).hex().upper(), 0.0, 0.0, 1, 1, now, now)
    )
    db.commit()
