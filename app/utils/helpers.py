from datetime import datetime, date
from decimal import Decimal
import os
from werkzeug.utils import secure_filename
from flask import current_app


ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_file(file, subfolder='items'):
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        filename = f"{timestamp}_{filename}"
        upload_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], subfolder)
        os.makedirs(upload_dir, exist_ok=True)
        filepath = os.path.join(upload_dir, filename)
        file.save(filepath)
        return filename
    return None


def delete_uploaded_file(filename, subfolder='items'):
    if filename:
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], subfolder, filename)
        if os.path.exists(filepath):
            os.remove(filepath)


def format_currency(value):
    if value is None:
        return '0.00'
    return f"{float(value):,.2f}"


def format_number(value, decimals=2):
    if value is None:
        return '0'
    return f"{float(value):,.{decimals}f}"


def parse_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None


def safe_decimal(value, default=Decimal('0')):
    try:
        return Decimal(str(value)) if value else default
    except Exception:
        return default
