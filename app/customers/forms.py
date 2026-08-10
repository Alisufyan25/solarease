from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    IntegerField,
    DecimalField,
    SelectField,
    DateField,
    TextAreaField,
    SubmitField,
    FieldList,
    FormField,
    BooleanField,
)
from wtforms.validators import DataRequired, Optional, NumberRange, Length

from app.models.enums import PropertyType, SystemType, ConnectionType


def enum_choices(enum_cls, include_blank=False):
    choices = [(m.value, m.label) for m in enum_cls]
    if include_blank:
        choices.insert(0, ("", "-- Select --"))
    return choices


class AddressPropertyForm(FlaskForm):
    """Combined address + property form — one screen instead of two."""

    # Address
    street = StringField("Street address", validators=[DataRequired(), Length(max=255)])
    area = StringField("Area / Town", validators=[Optional(), Length(max=100)])
    city = StringField("City", validators=[DataRequired(), Length(max=100)])
    province = SelectField(
        "Province",
        choices=[
            ("Sindh", "Sindh"),
            ("Punjab", "Punjab"),
            ("Khyber Pakhtunkhwa", "Khyber Pakhtunkhwa"),
            ("Balochistan", "Balochistan"),
            ("Islamabad", "Islamabad Capital Territory"),
            ("Gilgit-Baltistan", "Gilgit-Baltistan"),
            ("Azad Kashmir", "Azad Kashmir"),
        ],
        validators=[DataRequired()],
    )
    postal_code = StringField("Postal code", validators=[Optional(), Length(max=20)])

    # Property
    property_name = StringField(
        "Property label", validators=[Optional(), Length(max=150)]
    )
    property_type = SelectField(
        "Property type", choices=enum_choices(PropertyType), validators=[DataRequired()]
    )
    number_of_floors = IntegerField(
        "Number of floors", validators=[Optional(), NumberRange(min=1, max=50)]
    )
    roof_area_sqft = DecimalField(
        "Total roof area (sq ft)",
        places=2,
        validators=[Optional(), NumberRange(min=0, max=1000000)],
    )
    roof_material = SelectField(
        "Roof material",
        choices=[
            ("", "-- Select --"),
            ("RCC / Concrete", "RCC / Concrete"),
            ("Metal Sheet", "Metal Sheet"),
            ("Tiles", "Tiles"),
            ("Asbestos", "Asbestos"),
            ("Other", "Other"),
        ],
        validators=[Optional()],
    )
    submit = SubmitField("Save property")


class EnergyRequirementForm(FlaskForm):
    """Section 4 of the project document."""

    property_id = SelectField("Property", coerce=int, validators=[DataRequired()])

    monthly_units_kwh = DecimalField(
        "Monthly electricity units (kWh)",
        places=2,
        validators=[
            DataRequired(message="Enter your monthly units from your bill."),
            NumberRange(min=1, max=200000, message="Enter a value between 1 and 200,000."),
        ],
    )
    avg_monthly_bill = DecimalField(
        "Average monthly bill (PKR)",
        places=2,
        validators=[Optional(), NumberRange(min=0)],
    )
    available_roof_area = DecimalField(
        "Roof area available for panels (sq ft)",
        places=2,
        validators=[Optional(), NumberRange(min=0)],
    )
    required_backup_hours = DecimalField(
        "Backup hours needed",
        places=1,
        default=0,
        validators=[Optional(), NumberRange(min=0, max=24)],
    )
    preferred_system_type = SelectField(
        "Preferred system type",
        choices=enum_choices(SystemType, include_blank=True),
        validators=[Optional()],
    )
    connection_type = SelectField(
        "Electricity connection",
        choices=enum_choices(ConnectionType, include_blank=True),
        validators=[Optional()],
    )
    budget_min = DecimalField(
        "Budget from (PKR)", places=2, validators=[Optional(), NumberRange(min=0)]
    )
    budget_max = DecimalField(
        "Budget to (PKR)", places=2, validators=[Optional(), NumberRange(min=0)]
    )
    preferred_install_date = DateField(
        "Preferred installation date", validators=[Optional()]
    )
    submit = SubmitField("Calculate my system")

    def validate_budget_max(self, field):
        if field.data and self.budget_min.data and field.data < self.budget_min.data:
            raise ValueError("Maximum budget cannot be lower than the minimum.")
