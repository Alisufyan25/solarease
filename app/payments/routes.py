from datetime import datetime, timezone

from flask import render_template, redirect, url_for, flash, request, abort
from flask_login import current_user, login_required

from app.payments import payments_bp
from app.auth.decorators import finance_required, customer_required, staff_required
from app.extensions import db
from app.models import Payment, PaymentInstallment, PaymentStatus, PaymentMethod
from app.services import operations as ops


@payments_bp.route("/")
@finance_required
def listing():
    q = Payment.query
    status = request.args.get("status")
    if status:
        try:
            q = q.filter_by(status=PaymentStatus(status))
        except ValueError:
            pass
    page = request.args.get("page", 1, type=int)
    pg = q.order_by(Payment.created_at.desc()).paginate(
        page=page, per_page=20, error_out=False)

    outstanding = sum(float(p.balance_due) for p in Payment.query.all())
    collected = sum(float(p.amount_paid) for p in Payment.query.all())
    awaiting = Payment.query.filter_by(
        status=PaymentStatus.VERIFICATION_REQUIRED).count()

    return render_template("payments/listing.html", pagination=pg,
                           payments=pg.items, statuses=list(PaymentStatus),
                           current_status=status, outstanding=outstanding,
                           collected=collected, awaiting=awaiting)


@payments_bp.route("/mine")
@customer_required
def my_payments():
    rows = (Payment.query.filter_by(customer_id=current_user.customer.id)
            .order_by(Payment.created_at.desc()).all())
    return render_template("payments/my_payments.html", payments=rows)


@payments_bp.route("/<int:payment_id>")
@login_required
def detail(payment_id):
    p = Payment.query.get_or_404(payment_id)
    if current_user.is_customer and p.customer_id != current_user.customer.id:
        abort(404)
    return render_template("payments/detail.html", p=p,
                           methods=list(PaymentMethod))


@payments_bp.route("/installments/<int:inst_id>/record", methods=["POST"])
@login_required
def record(inst_id):
    """Customer records that they've paid. It counts only once finance verifies."""
    inst = PaymentInstallment.query.get_or_404(inst_id)
    payment = inst.payment

    if current_user.is_customer and payment.customer_id != current_user.customer.id:
        abort(404)

    amount = request.form.get("paid_amount", type=float)
    if not amount or amount <= 0:
        flash("Enter the amount you paid.", "danger")
        return redirect(url_for("payments.detail", payment_id=payment.id))

    inst.paid_amount = amount
    inst.paid_at = datetime.now(timezone.utc)
    inst.transaction_ref = request.form.get("transaction_ref")
    try:
        inst.method = PaymentMethod(request.form.get("method"))
    except ValueError:
        inst.method = PaymentMethod.BANK_TRANSFER
    inst.is_verified = False
    payment.recalculate()
    db.session.commit()

    flash("Recorded. Finance will confirm it shortly.", "success")
    return redirect(url_for("payments.detail", payment_id=payment.id))


@payments_bp.route("/installments/<int:inst_id>/verify", methods=["POST"])
@finance_required
def verify(inst_id):
    inst = PaymentInstallment.query.get_or_404(inst_id)
    if not inst.paid_amount or float(inst.paid_amount) <= 0:
        flash("Nothing has been paid against this installment yet.", "warning")
        return redirect(url_for("payments.detail", payment_id=inst.payment_id))

    ops.verify_installment(inst, current_user.id)
    db.session.commit()
    flash(f"{inst.label} verified.", "success")
    return redirect(url_for("payments.detail", payment_id=inst.payment_id))
