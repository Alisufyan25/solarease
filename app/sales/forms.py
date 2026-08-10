from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField, SubmitField
from wtforms.validators import DataRequired, Optional, Length

from app.models.enums import LeadStatus


class LeadFilterForm(FlaskForm):
    q = StringField("Search", validators=[Optional(), Length(max=100)])
    status = SelectField(
        "Status",
        choices=[("", "All statuses")] + [(m.value, m.label) for m in LeadStatus],
        validators=[Optional()],
    )
    submit = SubmitField("Filter")


class LeadNoteForm(FlaskForm):
    note = TextAreaField(
        "Note", validators=[DataRequired(), Length(min=2, max=2000)]
    )
    submit = SubmitField("Add note")


class AssignRepForm(FlaskForm):
    sales_rep_id = SelectField("Sales representative", coerce=int, validators=[Optional()])
    submit = SubmitField("Assign")
