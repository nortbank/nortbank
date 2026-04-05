import os
import sqlite3
from datetime import timedelta
from flask import Flask, render_template, request, redirect, url_for, session, flash
from utils.db import get_db, init_db, close_db
from utils.auth import (
    check_password,
    hash_password,
    get_user_by_id,
    get_user_by_username,
    login_required,
    admin_required,
    record_login_attempt,
)
from utils.helpers import (
    generate_account_number,
    generate_txn_id,
    current_timestamp,
    format_currency,
    status_badge,
    type_badge,
    create_audit_log,
)
from utils.validators import (
    RegisterForm,
    LoginForm,
    DepositForm,
    WithdrawForm,
    CancelWithdrawForm,
    ProfileForm,
    AdminLoginForm,
    AdminDecisionForm,
    ToggleUserStatusForm,
)


def create_app():
    app = Flask(__name__, template_folder='templates', static_folder='static')
    app.config.update(
        SECRET_KEY=os.environ.get('SECRET_KEY', 'dev-secret-key-change-me'),
        DATABASE=os.path.join(app.root_path, 'instance', 'nortbank.db'),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', 'False') == 'True',
        PERMANENT_SESSION_LIFETIME=timedelta(hours=1),
        WTF_CSRF_ENABLED=True,
        WTF_CSRF_TIME_LIMIT=None,
        ADMIN_USERNAME=os.environ.get('ADMIN_USERNAME', 'admin'),
        ADMIN_PASSWORD=os.environ.get('ADMIN_PASSWORD', 'admin123'),
    )

    app.teardown_appcontext(close_db)

    # Initialize database on first request
    with app.app_context():
        init_db()

    @app.before_request
    def before_request():
        session.permanent = True

    @app.context_processor
    def inject_globals():
        return {
            'format_currency': format_currency,
            'status_badge': status_badge,
            'type_badge': type_badge,
            'current_user': get_current_user(),
            'current_admin': get_current_admin(),
        }

    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/register', methods=['GET', 'POST'])
    def register():
        form = RegisterForm()
        if form.validate_on_submit():
            username = form.username.data.strip()
            if get_user_by_username(username):
                flash('This username is already taken.', 'error')
                return redirect(url_for('register'))

            db = get_db()
            password_hash = hash_password(form.password.data)
            account_number = generate_account_number()
            now = current_timestamp()
            try:
                with db:
                    db.execute(
                        '''INSERT INTO users (full_name, username, password_hash, account_number, balance, reserved_balance, is_active, is_admin, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                        (
                            form.full_name.data.strip(),
                            username,
                            password_hash,
                            account_number,
                            0.0,
                            0.0,
                            1,
                            0,
                            now,
                            now,
                        ),
                    )
                    user_id = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()['id']
                    create_audit_log(db, 'user', user_id, 'register', 'user', user_id, 'New user created.')
                flash('Your account has been created. Please login.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Unable to create account. Please try a different username.', 'error')
        return render_template('register.html', form=form)

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        form = LoginForm()
        if form.validate_on_submit():
            username = form.username.data.strip()
            password = form.password.data
            user = get_user_by_username(username)
            success = False
            if user and user['is_active'] and check_password(user['password_hash'], password):
                session.clear()
                session['user_id'] = user['id']
                flash('Welcome back!', 'success')
                success = True
                return redirect(url_for('dashboard'))
            record_login_attempt(username, request.remote_addr, success)
            flash('Invalid username or password.', 'error')
        return render_template('login.html', form=form)

    @app.route('/logout')
    def logout():
        session.clear()
        flash('You have been logged out.', 'success')
        return redirect(url_for('index'))

    @app.route('/dashboard')
    @login_required
    def dashboard():
        user = get_current_user()
        available_balance = user['balance'] - user['reserved_balance']
        recent_transactions = get_db().execute(
            'SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id WHERE t.user_id = ? ORDER BY t.created_at DESC LIMIT 5',
            (user['id'],),
        ).fetchall()
        return render_template('dashboard.html', user=user, available_balance=available_balance, recent_transactions=recent_transactions)

    @app.route('/deposit', methods=['GET', 'POST'])
    @login_required
    def deposit():
        user = get_current_user()
        form = DepositForm()
        if form.validate_on_submit():
            amount = float(form.amount.data)
            proof_reference = form.proof_reference.data.strip()
            note = form.note.data.strip() if form.note.data else ''
            db = get_db()
            try:
                with db:
                    cursor = db.execute(
                        '''INSERT INTO transactions (txn_id, user_id, type, amount, status, note, proof_reference, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                        (generate_txn_id(), user['id'], 'deposit', amount, 'pending', note, proof_reference, current_timestamp(), current_timestamp()),
                    )
                    transaction_id = cursor.lastrowid
                    create_audit_log(db, 'user', user['id'], 'deposit_request', 'transaction', transaction_id, f'Deposit request for {amount} submitted.')
                flash('Deposit request submitted. Waiting for admin verification.', 'success')
                return redirect(url_for('dashboard'))
            except sqlite3.DatabaseError:
                flash('Unable to submit deposit request. Please try again.', 'error')
        return render_template('deposit.html', form=form)

    @app.route('/withdraw', methods=['GET', 'POST'])
    @login_required
    def withdraw():
        user = get_current_user()
        form = WithdrawForm()
        available_balance = user['balance'] - user['reserved_balance']
        if form.validate_on_submit():
            amount = float(form.amount.data)
            destination_info = form.destination_info.data.strip()
            note = form.note.data.strip() if form.note.data else ''
            if amount > available_balance:
                flash('Amount exceeds your available balance.', 'error')
                return redirect(url_for('withdraw'))
            db = get_db()
            try:
                with db:
                    cursor = db.execute(
                        'UPDATE users SET reserved_balance = reserved_balance + ? WHERE id = ? AND is_active = 1 AND (balance - reserved_balance) >= ?',
                        (amount, user['id'], amount),
                    )
                    if cursor.rowcount == 0:
                        raise sqlite3.IntegrityError()
                    txn_cursor = db.execute(
                        '''INSERT INTO transactions (txn_id, user_id, type, amount, status, note, destination_info, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                        (generate_txn_id(), user['id'], 'withdraw', amount, 'pending', note, destination_info, current_timestamp(), current_timestamp()),
                    )
                    transaction_id = txn_cursor.lastrowid
                    create_audit_log(db, 'user', user['id'], 'withdraw_request', 'transaction', transaction_id, f'Withdraw request for {amount} created.')
                flash('Withdraw request submitted. Waiting for admin confirmation.', 'success')
                return redirect(url_for('dashboard'))
            except sqlite3.DatabaseError:
                flash('Unable to submit withdraw request. Please try again.', 'error')
        return render_template('withdraw.html', form=form, available_balance=available_balance)

    @app.route('/withdraw/<int:transaction_id>/cancel', methods=['POST'])
    @login_required
    def cancel_withdraw(transaction_id):
        user = get_current_user()
        db = get_db()
        transaction = db.execute(
            'SELECT * FROM transactions WHERE id = ? AND user_id = ? AND type = ? AND status = ?',
            (transaction_id, user['id'], 'withdraw', 'pending'),
        ).fetchone()
        if not transaction:
            flash('Unable to cancel this withdraw request.', 'error')
            return redirect(url_for('history'))
        try:
            with db:
                db.execute(
                    'UPDATE users SET reserved_balance = reserved_balance - ? WHERE id = ? AND reserved_balance >= ?',
                    (transaction['amount'], user['id'], transaction['amount']),
                )
                db.execute(
                    'UPDATE transactions SET status = ?, updated_at = ?, processed_at = ? WHERE id = ?',
                    ('cancelled', current_timestamp(), current_timestamp(), transaction_id),
                )
                create_audit_log(db, 'user', user['id'], 'withdraw_cancel', 'transaction', transaction_id, 'User cancelled pending withdraw request.')
            flash('Withdraw request cancelled successfully.', 'success')
        except sqlite3.DatabaseError:
            flash('Unable to cancel the withdraw request. Please try again.', 'error')
        return redirect(url_for('history'))

    @app.route('/history')
    @login_required
    def history():
        user = get_current_user()
        form = CancelWithdrawForm()
        status_filter = request.args.get('status', '').lower()
        allowed_status = ['pending', 'approved', 'rejected', 'cancelled']
        query = 'SELECT * FROM transactions WHERE user_id = ?'
        params = [user['id']]
        if status_filter in allowed_status:
            query += ' AND status = ?'
            params.append(status_filter)
        query += ' ORDER BY created_at DESC'
        transactions = get_db().execute(query, tuple(params)).fetchall()
        return render_template('history.html', transactions=transactions, status_filter=status_filter, form=form)

    @app.route('/profile', methods=['GET', 'POST'])
    @login_required
    def profile():
        user = get_current_user()
        form = ProfileForm(obj=user)
        if form.validate_on_submit():
            full_name = form.full_name.data.strip()
            db = get_db()
            try:
                with db:
                    if form.password.data:
                        password_hash = hash_password(form.password.data)
                        db.execute(
                            'UPDATE users SET full_name = ?, password_hash = ?, updated_at = ? WHERE id = ?',
                            (full_name, password_hash, current_timestamp(), user['id']),
                        )
                    else:
                        db.execute(
                            'UPDATE users SET full_name = ?, updated_at = ? WHERE id = ?',
                            (full_name, current_timestamp(), user['id']),
                        )
                    create_audit_log(db, 'user', user['id'], 'profile_update', 'user', user['id'], 'User updated profile settings.')
                flash('Profile updated successfully.', 'success')
                return redirect(url_for('profile'))
            except sqlite3.DatabaseError:
                flash('Unable to update profile. Please try again.', 'error')
        return render_template('profile.html', form=form)

    @app.route('/admin/login', methods=['GET', 'POST'])
    def admin_login():
        form = AdminLoginForm()
        if form.validate_on_submit():
            username = form.username.data.strip()
            password = form.password.data
            user = get_user_by_username(username)
            if user and user['is_admin'] and user['is_active'] and check_password(user['password_hash'], password):
                session.clear()
                session['admin_id'] = user['id']
                flash('Admin login successful.', 'success')
                return redirect(url_for('admin_dashboard'))
            flash('Invalid admin username or password.', 'error')
        return render_template('admin/login.html', form=form)

    @app.route('/admin/logout')
    def admin_logout():
        session.clear()
        flash('Admin has been logged out.', 'success')
        return redirect(url_for('index'))

    @app.route('/admin/dashboard')
    @admin_required
    def admin_dashboard():
        db = get_db()
        totals = db.execute('SELECT COUNT(*) AS total FROM users').fetchone()
        active_users = db.execute('SELECT COUNT(*) AS active FROM users WHERE is_active = 1').fetchone()
        pending_deposits = db.execute("SELECT COUNT(*) AS total FROM transactions WHERE type = 'deposit' AND status = 'pending'").fetchone()
        pending_withdraws = db.execute("SELECT COUNT(*) AS total FROM transactions WHERE type = 'withdraw' AND status = 'pending'").fetchone()
        aggregate = db.execute('SELECT SUM(balance) AS total_balance, SUM(reserved_balance) AS total_reserved FROM users').fetchone()
        latest_requests = db.execute(
            '''SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id ORDER BY t.created_at DESC LIMIT 5''',
        ).fetchall()
        audit_items = db.execute('SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 5').fetchone()
        return render_template(
            'admin/dashboard.html',
            total_users=totals['total'],
            active_users=active_users['active'],
            pending_deposits=pending_deposits['total'],
            pending_withdraws=pending_withdraws['total'],
            total_balance=aggregate['total_balance'] or 0,
            total_reserved=aggregate['total_reserved'] or 0,
            latest_requests=latest_requests,
            audit_items=audit_items,
        )

    @app.route('/admin/deposits')
    @admin_required
    def admin_deposits():
        status_filter = request.args.get('status', '').lower()
        allowed_status = ['pending', 'approved', 'rejected']
        query = '''SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id WHERE t.type = 'deposit' '''
        params = []
        if status_filter in allowed_status:
            query += ' AND t.status = ?'
            params.append(status_filter)
        query += ' ORDER BY t.status DESC, t.created_at DESC'
        deposits = get_db().execute(query, tuple(params)).fetchall()
        return render_template('admin/deposits.html', deposits=deposits, status_filter=status_filter)

    def admin_transaction_detail(transaction_id):
        transaction = get_db().execute(
            'SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id WHERE t.id = ?',
            (transaction_id,),
        ).fetchone()
        return transaction

    def process_deposit_action(transaction_id, admin_id, action, admin_note):
        db = get_db()
        transaction = admin_transaction_detail(transaction_id)
        if not transaction or transaction['type'] != 'deposit' or transaction['status'] != 'pending':
            return False
        now = current_timestamp()
        try:
            with db:
                if action == 'approved':
                    db.execute(
                        'UPDATE users SET balance = balance + ? WHERE id = ?',
                        (transaction['amount'], transaction['user_id']),
                    )
                db.execute(
                    'UPDATE transactions SET status = ?, admin_note = ?, approved_by_admin_id = ?, processed_at = ?, updated_at = ? WHERE id = ? AND status = ?',
                    (action, admin_note, admin_id, now, now, transaction_id, 'pending'),
                )
                create_audit_log(
                    db,
                    'admin',
                    admin_id,
                    f'deposit_{action}',
                    'transaction',
                    transaction_id,
                    f'Deposit {action} by admin.',
                )
            return True
        except sqlite3.DatabaseError:
            return False

    @app.route('/admin/deposits/<int:transaction_id>', methods=['GET', 'POST'])
    @admin_required
    def admin_deposit_detail(transaction_id):
        form = AdminDecisionForm()
        transaction = admin_transaction_detail(transaction_id)
        if not transaction:
            flash('Deposit request not found.', 'error')
            return redirect(url_for('admin_deposits'))
        if form.validate_on_submit():
            action = form.action.data
            if action not in ('approved', 'rejected'):
                flash('Invalid action.', 'error')
                return redirect(url_for('admin_deposit_detail', transaction_id=transaction_id))
            if process_deposit_action(transaction_id, session['admin_id'], action, form.admin_note.data.strip() if form.admin_note.data else ''):
                flash('Deposit request updated successfully.', 'success')
            else:
                flash('Unable to update deposit request. Please check status and try again.', 'error')
            return redirect(url_for('admin_deposit_detail', transaction_id=transaction_id))
        return render_template('admin/deposit_detail.html', transaction=transaction, form=form)

    @app.route('/admin/withdraws')
    @admin_required
    def admin_withdraws():
        status_filter = request.args.get('status', '').lower()
        allowed_status = ['pending', 'approved', 'rejected', 'cancelled']
        query = '''SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id WHERE t.type = 'withdraw' '''
        params = []
        if status_filter in allowed_status:
            query += ' AND t.status = ?'
            params.append(status_filter)
        query += ' ORDER BY t.status DESC, t.created_at DESC'
        withdraws = get_db().execute(query, tuple(params)).fetchall()
        return render_template('admin/withdraws.html', withdraws=withdraws, status_filter=status_filter)

    def process_withdraw_action(transaction_id, admin_id, action, admin_note):
        db = get_db()
        transaction = admin_transaction_detail(transaction_id)
        if not transaction or transaction['type'] != 'withdraw' or transaction['status'] != 'pending':
            return False
        now = current_timestamp()
        try:
            with db:
                if action == 'approved':
                    cursor = db.execute(
                        'UPDATE users SET reserved_balance = reserved_balance - ?, balance = balance - ? WHERE id = ? AND reserved_balance >= ? AND balance >= ?',
                        (transaction['amount'], transaction['amount'], transaction['user_id'], transaction['amount'], transaction['amount']),
                    )
                    if cursor.rowcount == 0:
                        return False
                else:
                    cursor = db.execute(
                        'UPDATE users SET reserved_balance = reserved_balance - ? WHERE id = ? AND reserved_balance >= ?',
                        (transaction['amount'], transaction['user_id'], transaction['amount']),
                    )
                    if cursor.rowcount == 0:
                        return False
                db.execute(
                    'UPDATE transactions SET status = ?, admin_note = ?, approved_by_admin_id = ?, processed_at = ?, updated_at = ? WHERE id = ? AND status = ?',
                    (action, admin_note, admin_id, now, now, transaction_id, 'pending'),
                )
                create_audit_log(
                    db,
                    'admin',
                    admin_id,
                    f'withdraw_{action}',
                    'transaction',
                    transaction_id,
                    f'Withdraw {action} by admin.',
                )
            return True
        except sqlite3.DatabaseError:
            return False

    @app.route('/admin/withdraws/<int:transaction_id>', methods=['GET', 'POST'])
    @admin_required
    def admin_withdraw_detail(transaction_id):
        form = AdminDecisionForm()
        transaction = admin_transaction_detail(transaction_id)
        if not transaction:
            flash('Withdraw request not found.', 'error')
            return redirect(url_for('admin_withdraws'))
        if form.validate_on_submit():
            action = form.action.data
            if action not in ('approved', 'rejected'):
                flash('Invalid action.', 'error')
                return redirect(url_for('admin_withdraw_detail', transaction_id=transaction_id))
            if process_withdraw_action(transaction_id, session['admin_id'], action, form.admin_note.data.strip() if form.admin_note.data else ''):
                flash('Withdraw request updated successfully.', 'success')
            else:
                flash('Unable to update withdraw request. Please check status and try again.', 'error')
            return redirect(url_for('admin_withdraw_detail', transaction_id=transaction_id))
        return render_template('admin/withdraw_detail.html', transaction=transaction, form=form)

    @app.route('/admin/transactions')
    @admin_required
    def admin_transactions():
        status_filter = request.args.get('status', '').lower()
        type_filter = request.args.get('type', '').lower()
        username_filter = request.args.get('username', '').strip()
        query = '''SELECT t.*, u.username FROM transactions t JOIN users u ON t.user_id = u.id'''
        params = []
        conditions = []
        if status_filter in ('pending', 'approved', 'rejected', 'cancelled'):
            conditions.append('t.status = ?')
            params.append(status_filter)
        if type_filter in ('deposit', 'withdraw'):
            conditions.append('t.type = ?')
            params.append(type_filter)
        if username_filter:
            conditions.append('u.username LIKE ?')
            params.append(f'%{username_filter}%')
        if conditions:
            query += ' WHERE ' + ' AND '.join(conditions)
        query += ' ORDER BY t.created_at DESC'
        transactions = get_db().execute(query, tuple(params)).fetchall()
        return render_template('admin/transactions.html', transactions=transactions, status_filter=status_filter, type_filter=type_filter, username_filter=username_filter)

    @app.route('/admin/users')
    @admin_required
    def admin_users():
        users = get_db().execute('SELECT * FROM users ORDER BY created_at DESC').fetchall()
        return render_template('admin/users.html', users=users)

    @app.route('/admin/users/<int:user_id>', methods=['GET', 'POST'])
    @admin_required
    def admin_user_detail(user_id):
        user = get_user_by_id(user_id)
        if not user:
            flash('User not found.', 'error')
            return redirect(url_for('admin_users'))
        form = ToggleUserStatusForm()
        transactions = get_db().execute('SELECT * FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 10', (user_id,)).fetchall()
        return render_template('admin/user_detail.html', user=user, transactions=transactions, form=form)

    @app.route('/admin/users/<int:user_id>/toggle-status', methods=['POST'])
    @admin_required
    def admin_toggle_user_status(user_id):
        form = ToggleUserStatusForm()
        if form.validate_on_submit():
            user = get_user_by_id(user_id)
            if not user:
                flash('User not found.', 'error')
                return redirect(url_for('admin_users'))
            new_status = 0 if user['is_active'] else 1
            db = get_db()
            try:
                with db:
                    db.execute('UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?', (new_status, current_timestamp(), user_id))
                    create_audit_log(
                        db,
                        'admin',
                        session['admin_id'],
                        'user_status_change',
                        'user',
                        user_id,
                        f'Admin changed user active state to {new_status}.',
                    )
                flash('User status updated successfully.', 'success')
            except sqlite3.DatabaseError:
                flash('Unable to update user status.', 'error')
        return redirect(url_for('admin_user_detail', user_id=user_id))

    @app.errorhandler(404)
    def not_found(error):
        return render_template('error.html', message='The page you are looking for does not exist.'), 404

    @app.errorhandler(500)
    def internal_error(error):
        return render_template('error.html', message='An unexpected error occurred. Please try again later.'), 500

    return app


def get_current_user():
    user_id = session.get('user_id')
    if not user_id:
        return None
    user = get_user_by_id(user_id)
    return user if user and user['is_active'] else None


def get_current_admin():
    admin_id = session.get('admin_id')
    if not admin_id:
        return None
    admin = get_user_by_id(admin_id)
    return admin if admin and admin['is_active'] and admin['is_admin'] else None


app = create_app()

if __name__ == '__main__':
    app.run(debug=True)
