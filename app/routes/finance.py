from flask import Blueprint, render_template, request, redirect, url_for, flash, make_response
from flask_login import login_required
from app.utils.decorators import permission_required, set_audit_fields
from app.extensions import db
from app.models import PaymentMethod, Payment, NoteDelivery, NoteDeliveryDetail, Client
from sqlalchemy import func
from datetime import datetime, date, timedelta

finance_bp = Blueprint('finance', __name__)


# ============ PAYMENT METHODS ============

@finance_bp.route('/methods')
@login_required
@permission_required('finance.methods')
def methods():
    methods = PaymentMethod.query.order_by(PaymentMethod.name).all()
    return render_template('finance/methods.html', methods=methods)


@finance_bp.route('/methods/store', methods=['POST'])
@login_required
@permission_required('finance.methods')
def store_method():
    name = request.form.get('name', '').strip()
    if not name:
        flash('El nombre es requerido.', 'danger')
        return redirect(url_for('finance.methods'))
    method = PaymentMethod(
        name=name,
        description=request.form.get('description', '').strip(),
        is_active=bool(request.form.get('is_active')),
    )
    db.session.add(method)
    db.session.commit()
    flash('Forma de pago creada.', 'success')
    return redirect(url_for('finance.methods'))


@finance_bp.route('/methods/<int:id>/update', methods=['POST'])
@login_required
@permission_required('finance.methods')
def update_method(id):
    method = PaymentMethod.query.get_or_404(id)
    method.name = request.form.get('name', method.name).strip()
    method.description = request.form.get('description', method.description or '').strip()
    method.is_active = bool(request.form.get('is_active'))
    db.session.commit()
    flash('Forma de pago actualizada.', 'success')
    return redirect(url_for('finance.methods'))


@finance_bp.route('/methods/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('finance.methods')
def destroy_method(id):
    method = PaymentMethod.query.get_or_404(id)
    db.session.delete(method)
    db.session.commit()
    flash('Forma de pago eliminada.', 'success')
    return redirect(url_for('finance.methods'))


# ============ PAYMENTS / FINANCE DASHBOARD ============

@finance_bp.route('/')
@login_required
@permission_required('finance.index')
def index():
    """Finance dashboard — payments with date filtering."""
    search = request.args.get('search', '').strip()
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')
    method_id = request.args.get('method_id', '')
    page = request.args.get('page', 1, type=int)

    query = Payment.query

    if search:
        query = query.filter(
            db.or_(
                Payment.reference.ilike(f'%{search}%'),
                Payment.observation.ilike(f'%{search}%'),
                Payment.id == int(search) if search.isdigit() else False,
            )
        )
    if date_from:
        query = query.filter(Payment.payment_date >= datetime.strptime(date_from, '%Y-%m-%d').date())
    if date_to:
        query = query.filter(Payment.payment_date <= datetime.strptime(date_to, '%Y-%m-%d').date())
    if method_id:
        query = query.filter(Payment.payment_method_id == int(method_id))

    pagination = query.order_by(Payment.payment_date.desc(), Payment.id.desc()).paginate(page=page, per_page=20, error_out=False)
    payments = pagination.items

    # Totals for filtered results
    total_query = query.with_entities(func.sum(Payment.amount), func.count())
    total_amount, total_count = total_query.first()
    total_amount = float(total_amount or 0)
    total_count = total_count or 0

    # Monthly summary (last 6 months)
    today = date.today()
    six_months_ago = today - timedelta(days=180)
    monthly = db.session.query(
        func.date_format(Payment.payment_date, '%Y-%m').label('month'),
        func.sum(Payment.amount).label('total'),
        func.count().label('count'),
    ).filter(
        Payment.payment_date >= six_months_ago
    ).group_by('month').order_by('month').all()

    payment_methods = PaymentMethod.query.filter_by(is_active=True).order_by(PaymentMethod.name).all()
    clients = Client.query.filter(Client.deleted_at.is_(None)).order_by(Client.name).all()

    return render_template('finance/index.html',
        payments=payments, pagination=pagination,
        total_amount=total_amount, total_count=total_count,
        monthly=monthly, payment_methods=payment_methods, clients=clients,
        search=search, date_from=date_from, date_to=date_to, method_id=method_id,
    )


@finance_bp.route('/store', methods=['POST'])
@login_required
@permission_required('finance.index')
def store_payment():
    """Register a new payment."""
    amount = request.form.get('amount', '')
    if not amount or float(amount) <= 0:
        flash('El monto es requerido y debe ser mayor a 0.', 'danger')
        return redirect(url_for('finance.index'))

    payment_date_str = request.form.get('payment_date', '')
    payment_date = datetime.strptime(payment_date_str, '%Y-%m-%d').date() if payment_date_str else date.today()

    payment = Payment(
        note_delivery_id=request.form.get('note_delivery_id') or None,
        client_id=request.form.get('client_id') or None,
        payment_method_id=request.form.get('payment_method_id') or None,
        amount=float(amount),
        reference=request.form.get('reference', '').strip(),
        payment_date=payment_date,
        observation=request.form.get('observation', '').strip(),
    )
    set_audit_fields(payment, is_create=True)
    db.session.add(payment)
    db.session.commit()
    flash('Pago registrado.', 'success')
    return redirect(url_for('finance.index'))


@finance_bp.route('/<int:id>/destroy', methods=['POST'])
@login_required
@permission_required('finance.index')
def destroy_payment(id):
    payment = Payment.query.get_or_404(id)
    db.session.delete(payment)
    db.session.commit()
    flash('Pago eliminado.', 'success')
    return redirect(url_for('finance.index'))


@finance_bp.route('/pdf')
@login_required
@permission_required('finance.index')
def pdf():
    """Export filtered payments as PDF."""
    date_from = request.args.get('date_from', '')
    date_to = request.args.get('date_to', '')

    query = Payment.query
    if date_from:
        query = query.filter(Payment.payment_date >= datetime.strptime(date_from, '%Y-%m-%d').date())
    if date_to:
        query = query.filter(Payment.payment_date <= datetime.strptime(date_to, '%Y-%m-%d').date())

    payments = query.order_by(Payment.payment_date.desc()).all()
    total = sum(float(p.amount or 0) for p in payments)
    today = date.today()

    html = render_template('finance/pdf.html',
        payments=payments, total=total, today=today,
        date_from=date_from, date_to=date_to,
    )
    try:
        from weasyprint import HTML
        pdf_bytes = HTML(string=html).write_pdf()
        response = make_response(pdf_bytes)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'inline; filename=pagos_{today}.pdf'
        return response
    except Exception:
        return html
