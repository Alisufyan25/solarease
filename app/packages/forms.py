from flask_wtf import FlaskForm
from wtforms import (
    StringField, IntegerField, DecimalField, SelectField,
    TextAreaField, BooleanField, SubmitField,
)
from wtforms.validators import DataRequired, Optional, NumberRange, Length

from app.models.enums import PropertyType


class PackageForm(FlaskForm):
    name = StringField("Package name", validators=[DataRequired(), Length(max=150)])
    system_type_id = SelectField("System type", coerce=int, validators=[DataRequired()])
    capacity_kw = DecimalField(
        "Capacity (kW)", places=2,
        validators=[DataRequired(), NumberRange(min=0.5, max=1000)],
    )
    suitable_for = SelectField(
        "Suitable for",
        choices=[("", "-- Any --")] + [(m.value, m.label) for m in PropertyType],
        validators=[Optional()],
    )
    description = TextAreaField("Description", validators=[Optional()])
    panel_count = IntegerField("Panel count", validators=[Optional(), NumberRange(min=1)])
    panel_watts = IntegerField(
        "Panel wattage (W)", default=550,
        validators=[Optional(), NumberRange(min=100, max=1000)],
    )
    inverter_spec = StringField("Inverter", validators=[Optional(), Length(max=150)])
    battery_spec = StringField("Battery", validators=[Optional(), Length(max=150)])
    structure_included = BooleanField("Mounting structure included", default=True)
    cables_included = BooleanField("Cables included", default=True)
    installation_included = BooleanField("Installation included", default=True)
    warranty_years = IntegerField(
        "Warranty (years)", validators=[Optional(), NumberRange(min=0, max=30)]
    )
    estimated_price = DecimalField(
        "Estimated price (PKR)", places=2,
        validators=[DataRequired(), NumberRange(min=0)],
    )
    is_active = BooleanField("Visible to customers", default=True)
    submit = SubmitField("Save package")
