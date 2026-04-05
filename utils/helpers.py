import uuid
from datetime import datetime


def generate_account_number():
    return uuid.uuid4().hex[:12].upper()


def generate_txn_id():
    return uuid.uuid4().hex.upper()


def current_timestamp():
    return datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')


def format_currency(amount):
    try:
        value = float(amount)
    except (TypeError, ValueError):
        return 'Rp 0.00'
    return f"Rp {value:,.2f}"


def status_badge(status):
    status = (status or '').lower()
    if status == 'approved':
        return 'badge-success'
    if status == 'pending':
        return 'badge-warning'
    if status == 'rejected':
        return 'badge-danger'
    if status == 'cancelled':
        return 'badge-secondary'
    return 'badge-light'


def type_badge(txn_type):
    txn_type = (txn_type or '').lower()
    if txn_type == 'deposit':
        return 'badge-info'
    if txn_type == 'withdraw':
        return 'badge-primary'
    return 'badge-light'


def create_audit_log(db, actor_type, actor_id, action, target_type=None, target_id=None, details=None):
    db.execute(
        '''INSERT INTO audit_logs (actor_type, actor_id, action, target_type, target_id, details, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (actor_type, actor_id, action, target_type, target_id, details, current_timestamp())
    )
