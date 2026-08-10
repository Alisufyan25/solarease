from flask import render_template, redirect, url_for, flash, request
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms import (StringField, DecimalField, IntegerField, SelectField,
                     TextAreaField, SubmitField)
from wtforms.validators import DataRequired, Optional, NumberRange, Length

from app.inventory import inventory_bp
from app.auth.decorators import inventory_required, staff_required
from app.extensions import db
from app.models import (Product, ProductCategory, Supplier, Inventory,
                        StockTransaction, StockTxnType)
from app.services import operations as ops


class ProductForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(max=150)])
    category_id = SelectField("Category", coerce=int, validators=[DataRequired()])
    supplier_id = SelectField("Supplier", coerce=int, validators=[Optional()])
    brand = StringField("Brand", validators=[Optional(), Length(max=100)])
    model = StringField("Model", validators=[Optional(), Length(max=100)])
    sku = StringField("SKU", validators=[Optional(), Length(max=60)])
    wattage = IntegerField("Wattage", validators=[Optional(), NumberRange(min=0)])
    unit = StringField("Unit", default="pcs", validators=[Optional(), Length(max=20)])
    purchase_price = DecimalField("Purchase price", places=2, validators=[Optional(), NumberRange(min=0)])
    selling_price = DecimalField("Selling price", places=2, validators=[Optional(), NumberRange(min=0)])
    warranty_months = IntegerField("Warranty (months)", validators=[Optional(), NumberRange(min=0)])
    minimum_stock_level = DecimalField("Reorder at", places=2, default=5, validators=[Optional(), NumberRange(min=0)])
    specification = TextAreaField("Specification", validators=[Optional()])
    submit = SubmitField("Save product")


class SupplierForm(FlaskForm):
    name = StringField("Supplier name", validators=[DataRequired(), Length(max=150)])
    contact_person = StringField("Contact person", validators=[Optional(), Length(max=120)])
    email = StringField("Email", validators=[Optional(), Length(max=150)])
    phone = StringField("Phone", validators=[Optional(), Length(max=25)])
    city = StringField("City", validators=[Optional(), Length(max=100)])
    address = TextAreaField("Address", validators=[Optional()])
    warranty_terms = TextAreaField("Warranty terms", validators=[Optional()])
    submit = SubmitField("Save supplier")


def _choices():
    cats = [(c.id, c.name) for c in ProductCategory.query.filter_by(is_active=True).all()]
    sups = [(0, "— None —")] + [(s.id, s.name) for s in Supplier.query.filter_by(is_active=True).all()]
    return cats, sups


@inventory_bp.route("/")
@staff_required
def products():
    q = Product.query.filter_by(is_active=True)
    cat = request.args.get("category", type=int)
    if cat:
        q = q.filter_by(category_id=cat)
    search = (request.args.get("q") or "").strip()
    if search:
        q = q.filter(Product.name.ilike(f"%{search}%"))

    rows = q.order_by(Product.name).all()
    if request.args.get("low") == "1":
        rows = [p for p in rows if p.is_low]

    stock_value = sum(p.on_hand * float(p.purchase_price or 0) for p in Product.query.all())
    low_count = sum(1 for p in Product.query.all() if p.is_low)

    return render_template("inventory/products.html", products=rows,
                           categories=ProductCategory.query.all(),
                           stock_value=stock_value, low_count=low_count,
                           search=search, current_cat=cat)


@inventory_bp.route("/new", methods=["GET", "POST"])
@inventory_required
def create_product():
    form = ProductForm()
    form.category_id.choices, form.supplier_id.choices = _choices()

    if form.validate_on_submit():
        p = Product(
            name=form.name.data.strip(), category_id=form.category_id.data,
            supplier_id=form.supplier_id.data or None,
            brand=form.brand.data, model=form.model.data,
            sku=form.sku.data or None, wattage=form.wattage.data,
            unit=form.unit.data or "pcs",
            purchase_price=form.purchase_price.data,
            selling_price=form.selling_price.data,
            warranty_months=form.warranty_months.data,
            specification=form.specification.data,
        )
        db.session.add(p)
        db.session.flush()
        db.session.add(Inventory(product_id=p.id,
                                 minimum_stock_level=form.minimum_stock_level.data or 0))
        db.session.commit()
        flash(f"{p.name} added. Record a purchase to put stock against it.", "success")
        return redirect(url_for("inventory.product_detail", product_id=p.id))

    return render_template("inventory/product_form.html", form=form, mode="create")


@inventory_bp.route("/<int:product_id>")
@staff_required
def product_detail(product_id):
    p = Product.query.get_or_404(product_id)
    txns = (StockTransaction.query.filter_by(product_id=p.id)
            .order_by(StockTransaction.created_at.desc()).limit(30).all())
    return render_template("inventory/product_detail.html", p=p, txns=txns,
                           suppliers=Supplier.query.filter_by(is_active=True).all(),
                           txn_types=list(StockTxnType))


@inventory_bp.route("/<int:product_id>/stock", methods=["POST"])
@inventory_required
def move_stock(product_id):
    p = Product.query.get_or_404(product_id)
    qty = request.form.get("quantity", type=float)
    if not qty or qty <= 0:
        flash("Enter a quantity above zero.", "danger")
        return redirect(url_for("inventory.product_detail", product_id=p.id))

    try:
        txn_type = StockTxnType(request.form.get("txn_type"))
    except ValueError:
        flash("Pick a movement type.", "danger")
        return redirect(url_for("inventory.product_detail", product_id=p.id))

    try:
        ops.move_stock(
            p, qty, txn_type, user_id=current_user.id,
            supplier_id=request.form.get("supplier_id", type=int) or None,
            unit_price=request.form.get("unit_price", type=float),
            reference=request.form.get("reference"),
            notes=request.form.get("notes"))
        db.session.commit()
        flash(f"{txn_type.label} recorded. On hand is now {p.on_hand:g}.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")

    return redirect(url_for("inventory.product_detail", product_id=p.id))


@inventory_bp.route("/suppliers")
@staff_required
def suppliers():
    return render_template("inventory/suppliers.html",
                           suppliers=Supplier.query.order_by(Supplier.name).all())


@inventory_bp.route("/suppliers/new", methods=["GET", "POST"])
@inventory_required
def create_supplier():
    form = SupplierForm()
    if form.validate_on_submit():
        db.session.add(Supplier(
            name=form.name.data.strip(), contact_person=form.contact_person.data,
            email=form.email.data, phone=form.phone.data, city=form.city.data,
            address=form.address.data, warranty_terms=form.warranty_terms.data))
        db.session.commit()
        flash("Supplier added.", "success")
        return redirect(url_for("inventory.suppliers"))
    return render_template("inventory/supplier_form.html", form=form)
