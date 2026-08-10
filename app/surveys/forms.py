from flask_wtf import FlaskForm
from wtforms import (StringField, TextAreaField, DateField, SelectField,
                     DecimalField, BooleanField, SubmitField)
from wtforms.validators import DataRequired, Optional, NumberRange, Length

from app.models.enums import SystemType


class SurveyRequestForm(FlaskForm):
    property_id = SelectField("Property", coerce=int, validators=[DataRequired()])
    preferred_date = DateField("Preferred date", validators=[DataRequired()])
    preferred_time_slot = SelectField("Time", choices=[
        ("09:00-12:00", "Morning (9am – 12pm)"),
        ("12:00-15:00", "Midday (12pm – 3pm)"),
        ("15:00-18:00", "Afternoon (3pm – 6pm)"),
    ], validators=[DataRequired()])
    contact_person = StringField("Who should we ask for", validators=[Optional(), Length(max=120)])
    contact_phone = StringField("Contact number", validators=[Optional(), Length(max=25)])
    special_instructions = TextAreaField("Anything we should know", validators=[Optional()])
    submit = SubmitField("Request survey")


class AssignEngineerForm(FlaskForm):
    engineer_id = SelectField("Engineer", coerce=int, validators=[DataRequired()])
    scheduled_date = DateField("Visit date", validators=[DataRequired()])
    scheduled_time = StringField("Time", validators=[Optional(), Length(max=20)])
    submit = SubmitField("Assign engineer")


class SurveyReportForm(FlaskForm):
    roof_length_ft = DecimalField("Roof length (ft)", places=2, validators=[Optional(), NumberRange(min=0)])
    roof_width_ft = DecimalField("Roof width (ft)", places=2, validators=[Optional(), NumberRange(min=0)])
    usable_area_sqft = DecimalField("Usable area (sq ft)", places=2, validators=[DataRequired(), NumberRange(min=1)])
    roof_material = SelectField("Roof material", choices=[
        ("RCC / Concrete", "RCC / Concrete"), ("Metal Sheet", "Metal Sheet"),
        ("Tiles", "Tiles"), ("Asbestos", "Asbestos"), ("Other", "Other")])
    roof_direction = SelectField("Facing", choices=[
        ("South", "South"), ("South-East", "South-East"), ("South-West", "South-West"),
        ("East", "East"), ("West", "West"), ("North", "North")])
    shading_conditions = TextAreaField("Shading", validators=[Optional()])
    distance_roof_to_inverter_ft = DecimalField("Roof to inverter (ft)", places=2, validators=[Optional()])
    meter_type = StringField("Meter type", validators=[Optional(), Length(max=80)])
    earthing_available = BooleanField("Earthing already available")
    recommended_capacity_kw = DecimalField("Recommended capacity (kW)", places=2,
                                           validators=[DataRequired(), NumberRange(min=0.5)])
    recommended_system_type = SelectField("System type",
                                          choices=[(m.value, m.label) for m in SystemType],
                                          validators=[DataRequired()])
    required_structure_type = StringField("Structure needed", validators=[Optional(), Length(max=120)])
    safety_requirements = TextAreaField("Safety requirements", validators=[Optional()])
    installation_challenges = TextAreaField("Challenges", validators=[Optional()])
    engineer_notes = TextAreaField("Notes", validators=[Optional()])
    is_feasible = BooleanField("Site is feasible", default=True)
    submit = SubmitField("Submit report")
