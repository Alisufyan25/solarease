from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    EqualTo,
    Regexp,
    Optional,
)

from app.models import User


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign in")


class RegistrationForm(FlaskForm):
    full_name = StringField(
        "Full name", validators=[DataRequired(), Length(min=3, max=150)]
    )
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=150)])
    phone = StringField(
        "Phone",
        validators=[
            DataRequired(),
            Regexp(r"^[0-9+\-\s()]{10,25}$", message="Enter a valid phone number."),
        ],
    )
    cnic = StringField("CNIC (optional)", validators=[Optional(), Length(max=20)])
    company_name = StringField(
        "Company name (for business customers)", validators=[Optional(), Length(max=150)]
    )
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(min=8, message="Use at least 8 characters."),
        ],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.lower().strip()).first():
            raise ValueError("An account with this email already exists.")


class ProfileForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=150)])
    phone = StringField("Phone", validators=[DataRequired(), Length(max=25)])
    cnic = StringField("CNIC", validators=[Optional(), Length(max=20)])
    company_name = StringField("Company name", validators=[Optional(), Length(max=150)])
    submit = SubmitField("Save changes")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField(
        "New password", validators=[DataRequired(), Length(min=8)]
    )
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update password")
