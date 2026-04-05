from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, DecimalField, TextAreaField, SubmitField, HiddenField
from wtforms.validators import DataRequired, Length, Regexp, EqualTo, Optional, NumberRange, ValidationError
import re

PASSWORD_PATTERN = re.compile(r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).+$')
USER_PATTERN = re.compile(r'^[A-Za-z0-9_]+$')


def strong_password(form, field):
    if field.data and not PASSWORD_PATTERN.match(field.data):
        raise ValidationError('Password must include uppercase, lowercase, and a number.')


class RegisterForm(FlaskForm):
    full_name = StringField('Full Name', validators=[DataRequired(message='Full name is required.'), Length(min=3, max=100)])
    username = StringField('Username', validators=[DataRequired(message='Username is required.'), Length(min=4, max=30), Regexp(USER_PATTERN, message='Only letters, numbers, and underscore are allowed.')])
    password = PasswordField('Password', validators=[DataRequired(message='Password is required.'), Length(min=8), strong_password])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(message='Confirm your password.'), EqualTo('password', message='Passwords must match.')])
    submit = SubmitField('Create Account')


class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(message='Username is required.'), Length(min=4, max=30)])
    password = PasswordField('Password', validators=[DataRequired(message='Password is required.')])
    submit = SubmitField('Login')


class DepositForm(FlaskForm):
    amount = DecimalField('Amount', validators=[DataRequired(message='Amount is required.'), NumberRange(min=1, max=100000000, message='Enter a valid amount between 1 and 100,000,000.')])
    proof_reference = StringField('Payment Reference', validators=[DataRequired(message='Payment reference is required.'), Length(min=3, max=120)])
    note = TextAreaField('Note', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Submit Deposit Request')


class WithdrawForm(FlaskForm):
    amount = DecimalField('Amount', validators=[DataRequired(message='Amount is required.'), NumberRange(min=1, max=100000000, message='Enter a valid amount between 1 and 100,000,000.')])
    destination_info = StringField('Destination Info', validators=[DataRequired(message='Destination info is required.'), Length(min=3, max=200)])
    note = TextAreaField('Note', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Submit Withdraw Request')


class CancelWithdrawForm(FlaskForm):
    submit = SubmitField('Cancel Withdraw')


class ProfileForm(FlaskForm):
    full_name = StringField('Full Name', validators=[DataRequired(message='Full name is required.'), Length(min=3, max=100)])
    password = PasswordField('New Password', validators=[Optional(), Length(min=8), strong_password])
    confirm_password = PasswordField('Confirm Password', validators=[Optional(), EqualTo('password', message='Passwords must match.')])
    submit = SubmitField('Update Profile')


class AdminLoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(message='Administrator username is required.'), Length(min=4, max=30)])
    password = PasswordField('Password', validators=[DataRequired(message='Password is required.')])
    submit = SubmitField('Login as Admin')


class AdminDecisionForm(FlaskForm):
    action = HiddenField('Action', validators=[DataRequired()])
    admin_note = TextAreaField('Admin Note', validators=[Optional(), Length(max=500)])
    submit = SubmitField('Submit')


class ToggleUserStatusForm(FlaskForm):
    submit = SubmitField('Update Status')
