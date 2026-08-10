from datetime import datetime, timezone

from flask import (render_template, redirect, url_for, flash, request,
                   send_file, abort)
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import (StringField, DecimalField, IntegerField, SelectField,
                     TextAreaField, SubmitField)
from wtforms.validators import DataRequired, Optional, NumberRange, Length

from app.quotations import quotations_bp
from app.auth.decorators import sales_required, customer_required, staff_required
from app.extensions import db
from app.models import (
    Quotation, QuotationItem, QuotationComment, QuotationStatus,
    Customer, SolarPackage, SurveyReport, Notification, SystemType,
)
from app.services import operations as ops
from app.services.pdf import quotation_pdf


# ------------------------------------------------------------- forms
class QuotationForm(FlaskForm):
    property_id = SelectField("Property", coerce=int, validators=[DataRequired()])
    package_id = SelectField("Base it on", coerce=int, validators=[Optional()])
    system_capacity_kw = DecimalField("Capacity (kW)", places=2,
                                      validators=[DataRequired(), NumberRange(min=0.5)])
    system_type = SelectField("System type",
                              choices=[(m.value, m.label) for m in SystemType],
                              validators=[DataRequired()])
    validity_days = IntegerField("Valid for (days)", default=15,
                                 validators=[Optional(), NumberRange(min=1, max=120)])
    submit = SubmitField("Create quotation")


class ItemForm(FlaskForm):
    item_name = StringField("Item", validators=[DataRequired(), Length(max=150)])
    quantity = DecimalField("Quantity", places=2, validators=[DataRequired(), NumberRange(min=0.01)])
    unit = StringField("Unit", default="pcs", validators=[Optional(), Length(max=20)])
    unit_price = DecimalField("Unit price", places=2, validators=[DataRequired(), NumberRange(min=0)])
    submit = SubmitField("Add item")


class ChargesForm(FlaskForm):
    installation_charges = DecimalField("Installation", places=2, validators=[Optional(), NumberRange(min=0)])
    transportation_charges = DecimalField("Transport", places=2, validators=[Optional(), NumberRange(min=0)])
    tax_amount = DecimalField("Tax", places=2, validators=[Optional(), NumberRange(min=0)])
    discount_amount = DecimalField("Discount", places=2, validators=[Optional(), NumberRange(min=0)])
    payment_terms = TextAreaField("Payment terms", validators=[Optional()])
    warranty_terms = TextAreaField("Warranty terms", validators=[Optional()])
    submit = SubmitField("Save charges")


class CommentForm(FlaskForm):
    comment = TextAreaField("Comment", validators=[DataRequired(), Length(max=2000)])
    submit = SubmitField("Post")


# -------------------------------------------------------------- staff
@quotations_bp.route("/")
@staff_required
def listing():
    q = Quotation.query
    status = request.args.get("status")
    if status:
        try:
            q = q.filter_by(status=QuotationStatus(status))
        except ValueError:
            pass
    page = request.args.get("page", 1, type=int)
    pg = q.order_by(Quotation.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False)
    return render_template("quotations/listing.html", pagination=pg,
                           quotations=pg.items, statuses=list(QuotationStatus),
                           current_status=status)


@quotations_bp.route("/new/<int:customer_id>", methods=["GET", "POST"])
@sales_required
def create(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    if not customer.properties:
        flash("This customer has no property on file yet.", "warning")
        return redirect(url_for("sales.lead_detail", customer_id=customer_id))

    latest = customer.latest_requirement
    packages = SolarPackage.query.filter_by(is_active=True).order_by(
        SolarPackage.capacity_kw).all()

    form = QuotationForm()
    form.property_id.choices = [(p.id, p.display_name) for p in customer.properties]
    form.package_id.choices = [(0, "— No package —")] + [
        (p.id, f"{p.name} ({p.capacity_kw} kW)") for p in packages]

    # The survey report overrides the customer's own estimate when present
    report = (SurveyReport.query.join(SurveyReport.request)
              .filter_by(customer_id=customer.id)
              .order_by(SurveyReport.created_at.desc()).first())

    if request.method == "GET":
        if report:
            form.system_capacity_kw.data = report.recommended_capacity_kw
            if report.recommended_system_type:
                form.system_type.data = report.recommended_system_type.value
        elif latest and latest.recommended_capacity_kw:
            form.system_capacity_kw.data = latest.recommended_capacity_kw
            if latest.preferred_system_type:
                form.system_type.data = latest.preferred_system_type.value
        pre = request.args.get("package_id", type=int)
        if pre:
            form.package_id.data = pre

    if form.validate_on_submit():
        package = (db.session.get(SolarPackage, form.package_id.data)
                   if form.package_id.data else None)
        prop = next(p for p in customer.properties if p.id == form.property_id.data)
        q = ops.build_quotation(
            customer=customer, prop=prop,
            capacity_kw=form.system_capacity_kw.data,
            system_type=SystemType(form.system_type.data),
            created_by=current_user.id,
            package=package, survey_report=report,
            validity_days=form.validity_days.data or 15,
        )
        db.session.commit()
        flash(f"Quotation {q.quotation_number} created as a draft.", "success")
        return redirect(url_for("quotations.detail", quotation_id=q.id))

    return render_template("quotations/create.html", form=form, customer=customer,
                           latest=latest, report=report)


@quotations_bp.route("/<int:quotation_id>")
@login_required
def detail(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)

    # Customers may only open their own, and only once it has been sent.
    # 404 rather than 403 — a 403 would confirm the quotation exists.
    if current_user.is_customer:
        if q.customer_id != current_user.customer.id or q.status == QuotationStatus.DRAFT:
            abort(404)

    return render_template("quotations/detail.html", q=q,
                           item_form=ItemForm(),
                           charges_form=ChargesForm(obj=q),
                           comment_form=CommentForm())


@quotations_bp.route("/<int:quotation_id>/items", methods=["POST"])
@sales_required
def add_item(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)
    if not q.is_editable:
        flash("This quotation can't be edited any more.", "warning")
        return redirect(url_for("quotations.detail", quotation_id=q.id))

    form = ItemForm()
    if form.validate_on_submit():
        qty = float(form.quantity.data)
        price = float(form.unit_price.data)
        db.session.add(QuotationItem(
            quotation_id=q.id, item_name=form.item_name.data.strip(),
            quantity=qty, unit=form.unit.data or "pcs",
            unit_price=price, line_total=round(qty * price, 2),
            sort_order=len(q.items),
        ))
        db.session.flush()
        q.recalculate()
        db.session.commit()
        flash("Item added.", "success")
    else:
        flash("Check the item name, quantity and price.", "danger")
    return redirect(url_for("quotations.detail", quotation_id=q.id))


@quotations_bp.route("/<int:quotation_id>/items/<int:item_id>/delete", methods=["POST"])
@sales_required
def delete_item(quotation_id, item_id):
    q = Quotation.query.get_or_404(quotation_id)
    item = QuotationItem.query.filter_by(id=item_id, quotation_id=q.id).first_or_404()
    db.session.delete(item)
    db.session.flush()
    q.recalculate()
    db.session.commit()
    flash("Item removed.", "success")
    return redirect(url_for("quotations.detail", quotation_id=q.id))


@quotations_bp.route("/<int:quotation_id>/charges", methods=["POST"])
@sales_required
def update_charges(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)
    form = ChargesForm()
    if form.validate_on_submit():
        q.installation_charges = form.installation_charges.data or 0
        q.transportation_charges = form.transportation_charges.data or 0
        q.tax_amount = form.tax_amount.data or 0
        q.discount_amount = form.discount_amount.data or 0
        q.payment_terms = form.payment_terms.data
        q.warranty_terms = form.warranty_terms.data
        q.recalculate()
        db.session.commit()
        flash("Charges updated.", "success")
    return redirect(url_for("quotations.detail", quotation_id=q.id))


@quotations_bp.route("/<int:quotation_id>/send", methods=["POST"])
@sales_required
def send(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)
    if not q.items:
        flash("Add at least one line item before sending.", "warning")
        return redirect(url_for("quotations.detail", quotation_id=q.id))

    q.status = QuotationStatus.SENT
    q.sent_at = datetime.now(timezone.utc)
    Notification.send(
        q.customer.user_id, "Your quotation is ready",
        f"Quotation {q.quotation_number} for a {q.system_capacity_kw} kW system.",
        link_url=url_for("quotations.detail", quotation_id=q.id),
        kind="quotation_sent")
    db.session.commit()
    flash(f"{q.quotation_number} sent to the customer.", "success")
    return redirect(url_for("quotations.detail", quotation_id=q.id))


@quotations_bp.route("/<int:quotation_id>/pdf")
@login_required
def pdf(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)
    if current_user.is_customer and q.customer_id != current_user.customer.id:
        abort(404)
    buf = quotation_pdf(q)
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True,
                     download_name=f"{q.quotation_number}.pdf")


@quotations_bp.route("/<int:quotation_id>/comment", methods=["POST"])
@login_required
def comment(quotation_id):
    q = Quotation.query.get_or_404(quotation_id)
    form = CommentForm()
    if form.validate_on_submit():
        db.session.add(QuotationComment(
            quotation_id=q.id, user_id=current_user.id,
            comment=form.comment.data.strip(),
            is_internal=not current_user.is_customer and request.form.get("internal") == "1",
        ))
        db.session.commit()
        flash("Comment posted.", "success")
    return redirect(url_for("quotations.detail", quotation_id=q.id))


# ----------------------------------------------------------- customer
@quotations_bp.route("/mine")
@customer_required
def my_quotations():
    rows = (Quotation.query
            .filter(Quotation.customer_id == current_user.customer.id,
                    Quotation.status != QuotationStatus.DRAFT)
            .order_by(Quotation.created_at.desc()).all())
    return render_template("quotations/my_quotations.html", quotations=rows)


@quotations_bp.route("/<int:quotation_id>/approve", methods=["POST"])
@customer_required
def approve(quotation_id):
    q = Quotation.query.filter_by(
        id=quotation_id, customer_id=current_user.customer.id).first_or_404()

    if q.status not in (QuotationStatus.SENT, QuotationStatus.UNDER_REVIEW):
        flash("This quotation isn't awaiting your decision.", "warning")
        return redirect(url_for("quotations.detail", quotation_id=q.id))

    contract, payment, project = ops.approve_quotation(
        q, ip=request.remote_addr)
    db.session.commit()

    flash(f"Approved. Contract {contract.contract_number} is ready and your "
          f"payment schedule has been set up.", "success")
    return redirect(url_for("payments.detail", payment_id=payment.id))


@quotations_bp.route("/<int:quotation_id>/reject", methods=["POST"])
@customer_required
def reject(quotation_id):
    q = Quotation.query.filter_by(
        id=quotation_id, customer_id=current_user.customer.id).first_or_404()
    q.status = QuotationStatus.REJECTED
    q.rejection_reason = request.form.get("reason")
    q.responded_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Quotation rejected. We've let the sales team know.", "info")
    return redirect(url_for("quotations.my_quotations"))


@quotations_bp.route("/<int:quotation_id>/request-changes", methods=["POST"])
@customer_required
def request_changes(quotation_id):
    q = Quotation.query.filter_by(
        id=quotation_id, customer_id=current_user.customer.id).first_or_404()
    q.status = QuotationStatus.CHANGES_REQUESTED
    note = request.form.get("reason")
    if note:
        db.session.add(QuotationComment(
            quotation_id=q.id, user_id=current_user.id, comment=note))
    db.session.commit()
    flash("We've asked the sales team to revise it.", "info")
    return redirect(url_for("quotations.detail", quotation_id=q.id))
