# -*- coding: utf-8 -*-
"""
ParkFlow — स्मार्ट पार्किंग प्रणाली (Flask संस्करण)
नेपालका चालक, पार्किंग सञ्चालक र प्रशासकका लागि SRS अनुसारका
functional requirements लाई Flask + SQLAlchemy (SQLite) मा कार्यान्वयन गरिएको।
"""
import os
from datetime import datetime, date
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                    session, flash, abort)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config['SECRET_KEY'] = 'dev-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'parkflow.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)


# ----------------------------------------------------------------------
# डाटा मोडेलहरू (Models)
# ----------------------------------------------------------------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # driver | operator | admin
    phone = db.Column(db.String(40))
    vehicle = db.Column(db.String(120))
    lot_name = db.Column(db.String(120))
    active = db.Column(db.Boolean, default=True)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class ParkingSpot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20))
    lot = db.Column(db.String(120))
    location = db.Column(db.String(200))
    price = db.Column(db.Float, default=80.0)
    status = db.Column(db.String(20), default='available')  # available|reserved|occupied
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    owner = db.relationship('User')


class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    driver_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    spot_id = db.Column(db.Integer, db.ForeignKey('parking_spot.id'))
    date = db.Column(db.String(20))
    time = db.Column(db.String(20))
    duration = db.Column(db.Integer, default=1)
    status = db.Column(db.String(20), default='pending')  # pending|approved|rejected|cancelled|completed
    paid = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    driver = db.relationship('User')
    spot = db.relationship('ParkingSpot')

    @property
    def total(self):
        return round(self.spot.price * self.duration, 2)


class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey('reservation.id'))
    amount = db.Column(db.Float)
    method = db.Column(db.String(40))
    paid_at = db.Column(db.DateTime, default=datetime.utcnow)
    reservation = db.relationship('Reservation')


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    message = db.Column(db.String(300))
    type = db.Column(db.String(20), default='info')  # info|success|warn
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    read = db.Column(db.Boolean, default=False)


class Config(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    default_price = db.Column(db.Float, default=80.0)
    geofence_radius = db.Column(db.Integer, default=500)
    currency = db.Column(db.String(10), default='NPR')


def notify(user_id, message, type_='info'):
    db.session.add(Notification(user_id=user_id, message=message, type=type_))


# ----------------------------------------------------------------------
# प्रमाणीकरण (Auth) सहायक फङ्सनहरू
# ----------------------------------------------------------------------
def current_user():
    uid = session.get('user_id')
    return User.query.get(uid) if uid else None


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def role_required(role):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            u = current_user()
            if not u:
                return redirect(url_for('login'))
            if u.role != role:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco


@app.context_processor
def inject_globals():
    u = current_user()
    unread = 0
    if u and u.role == 'driver':
        unread = Notification.query.filter_by(user_id=u.id, read=False).count()
    open_count = ParkingSpot.query.filter_by(status='available').count()
    total_spots = ParkingSpot.query.count()
    return dict(current_user=u, unread_count=unread, open_count=open_count, total_spots=total_spots)


ROLE_LABEL = {'driver': 'चालक', 'operator': 'सञ्चालक', 'admin': 'प्रशासक'}


@app.context_processor
def inject_role_labels():
    return dict(role_label=ROLE_LABEL)


# ----------------------------------------------------------------------
# प्रमाणीकरण मार्गहरू (Auth routes)
# ----------------------------------------------------------------------
@app.route('/')
def index():
    if current_user():
        return redirect(url_for('home'))
    return redirect(url_for('login'))


@app.route('/home')
@login_required
def home():
    u = current_user()
    if u.role == 'driver':
        return redirect(url_for('driver_search'))
    if u.role == 'operator':
        return redirect(url_for('operator_spots'))
    return redirect(url_for('admin_users'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    role = request.values.get('role', 'driver')
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        role = request.form.get('role', 'driver')
        user = User.query.filter(db.func.lower(User.email) == email).first()
        if not user or not user.check_password(password):
            flash('इमेल र पासवर्ड मिल्दो कुनै खाता फेला परेन।', 'error')
        elif user.role != role:
            flash(f'त्यो खाता {ROLE_LABEL.get(user.role, user.role)} को रूपमा दर्ता छ, {ROLE_LABEL.get(role, role)} होइन।', 'error')
        elif not user.active:
            flash('यो खाता निष्क्रिय पारिएको छ। प्रशासकलाई सम्पर्क गर्नुहोस्।', 'error')
        else:
            session['user_id'] = user.id
            flash(f'फेरि स्वागत छ, {user.name.split(" ")[0]} जी।', 'success')
            return redirect(url_for('home'))
    return render_template('login.html', role=role)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if User.query.filter(db.func.lower(User.email) == email).first():
            flash('यो इमेलको खाता पहिले नै अवस्थित छ।', 'error')
            return render_template('register.html')
        user = User(
            name=request.form.get('name'),
            email=email,
            role='driver',
            phone=request.form.get('phone'),
            vehicle=f"{request.form.get('vehicleModel')} · {request.form.get('plate')}",
            active=True,
        )
        user.set_password(request.form.get('password'))
        db.session.add(user)
        db.session.commit()
        notify(user.id, f'ParkFlow मा स्वागत छ, {user.name.split(" ")[0]} जी! तपाईंको चालक खाता तयार भयो।', 'success')
        db.session.commit()
        session['user_id'] = user.id
        flash('खाता सिर्जना भयो — तपाईं अहिले लगइन हुनुभयो।', 'success')
        return redirect(url_for('home'))
    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('लगआउट भयो।', 'success')
    return redirect(url_for('login'))


# ----------------------------------------------------------------------
# चालक मार्गहरू (Driver routes) — R1-R7
# ----------------------------------------------------------------------
@app.route('/driver/search')
@role_required('driver')
def driver_search():
    loc = request.args.get('location', '')
    max_price = request.args.get('max_price', '300')
    try:
        max_price_f = float(max_price)
    except ValueError:
        max_price_f = 300.0
    q = ParkingSpot.query
    if loc:
        like = f'%{loc}%'
        q = q.filter((ParkingSpot.lot.ilike(like)) | (ParkingSpot.location.ilike(like)))
    spots = [s for s in q.all() if s.price <= max_price_f]
    return render_template('driver_search.html', spots=spots, location=loc, max_price=max_price_f, active_tab='search')


@app.route('/driver/reserve/<int:spot_id>', methods=['GET', 'POST'])
@role_required('driver')
def driver_reserve(spot_id):
    u = current_user()
    spot = ParkingSpot.query.get_or_404(spot_id)
    if request.method == 'GET':
        if spot.status != 'available':
            flash('यो पार्किंग सिट अब उपलब्ध छैन।', 'error')
            return redirect(url_for('driver_search'))
        return render_template('driver_reserve_form.html', spot=spot, today=date.today().isoformat(), active_tab='search')
    if spot.status != 'available':
        flash('यो पार्किंग सिट अब उपलब्ध छैन।', 'error')
        return redirect(url_for('driver_search'))
    res = Reservation(
        driver_id=u.id, spot_id=spot.id,
        date=request.form.get('date') or date.today().isoformat(),
        time=request.form.get('time') or '09:00',
        duration=int(request.form.get('duration') or 1),
        status='pending',
    )
    spot.status = 'reserved'
    db.session.add(res)
    db.session.flush()
    notify(u.id, f'{spot.code} ({spot.lot}) का लागि {res.date}, {res.time} बजे आरक्षण अनुरोध पठाइयो। सञ्चालकको स्वीकृतिको प्रतीक्षामा।', 'info')
    if spot.owner_id:
        notify(spot.owner_id, f'{u.name} बाट {spot.code} का लागि नयाँ आरक्षण अनुरोध आयो।', 'info')
    db.session.commit()
    flash('आरक्षण अनुरोध पठाइयो — सञ्चालकको स्वीकृतिको प्रतीक्षामा।', 'success')
    return redirect(url_for('driver_reservations'))


@app.route('/driver/reservations')
@role_required('driver')
def driver_reservations():
    u = current_user()
    res = Reservation.query.filter_by(driver_id=u.id).order_by(Reservation.created_at.desc()).all()
    return render_template('driver_reservations.html', reservations=res, active_tab='reserve')


@app.route('/driver/reservations/<int:res_id>/cancel', methods=['POST'])
@role_required('driver')
def driver_cancel(res_id):
    u = current_user()
    r = Reservation.query.filter_by(id=res_id, driver_id=u.id).first_or_404()
    r.status = 'cancelled'
    if r.spot.status == 'reserved':
        r.spot.status = 'available'
    notify(u.id, f'{r.spot.code} को आरक्षण रद्द गरियो।', 'warn')
    db.session.commit()
    flash('आरक्षण रद्द गरियो।', 'success')
    return redirect(url_for('driver_reservations'))


@app.route('/driver/navigate')
@app.route('/driver/navigate/<int:res_id>')
@role_required('driver')
def driver_navigate(res_id=None):
    u = current_user()
    approved = Reservation.query.filter_by(driver_id=u.id, status='approved').order_by(Reservation.created_at.desc()).all()
    active = None
    if res_id:
        active = next((r for r in approved if r.id == res_id), None)
    if not active and approved:
        active = approved[0]
    distance_km = eta = None
    if active:
        distance_km = round(1.2 + (active.spot.id % 9) * 0.4, 1)
        eta = round(distance_km * 3.2)
    return render_template('driver_navigate.html', active=active, distance_km=distance_km, eta=eta, active_tab='navigate')


@app.route('/driver/payments')
@app.route('/driver/pay/<int:res_id>', methods=['GET', 'POST'])
@role_required('driver')
def driver_payments(res_id=None):
    u = current_user()
    unpaid = Reservation.query.filter_by(driver_id=u.id, status='approved', paid=False).all()
    target = None
    if res_id:
        target = next((r for r in unpaid if r.id == res_id), None)
    if not target and unpaid:
        target = unpaid[0]

    if request.method == 'POST' and target:
        amount = target.total
        payment = Payment(reservation_id=target.id, amount=amount, method=request.form.get('method', 'क्रेडिट कार्ड'))
        db.session.add(payment)
        target.paid = True
        target.status = 'completed'
        db.session.flush()
        notify(u.id, f'{target.spot.code} का लागि रू {amount:,.0f} भुक्तानी पुष्टि भयो। रसिद #{payment.id}।', 'success')
        if target.spot.owner_id:
            notify(target.spot.owner_id, f'{target.spot.code} का लागि भुक्तानी प्राप्त भयो: रू {amount:,.0f}।', 'success')
        db.session.commit()
        flash('भुक्तानी पुष्टि भयो — रसिद पठाइयो।', 'success')
        return redirect(url_for('driver_payments'))

    history_ids = [r.id for r in Reservation.query.filter_by(driver_id=u.id).all()]
    history = Payment.query.filter(Payment.reservation_id.in_(history_ids)).order_by(Payment.paid_at.desc()).all() if history_ids else []
    return render_template('driver_payments.html', target=target, history=history, active_tab='payments')


@app.route('/driver/notifications')
@role_required('driver')
def driver_notifications():
    u = current_user()
    items = Notification.query.filter_by(user_id=u.id).order_by(Notification.created_at.desc()).all()
    for n in items:
        n.read = True
    db.session.commit()
    return render_template('driver_notifications.html', items=items, active_tab='notifications')


# ----------------------------------------------------------------------
# सञ्चालक मार्गहरू (Operator routes) — R1-R4
# ----------------------------------------------------------------------
@app.route('/operator/spots')
@role_required('operator')
def operator_spots():
    u = current_user()
    spots = ParkingSpot.query.filter_by(owner_id=u.id).all()
    return render_template('operator_spots.html', spots=spots, active_tab='spots')


@app.route('/operator/spots/<int:spot_id>/toggle', methods=['POST'])
@role_required('operator')
def operator_toggle_spot(spot_id):
    u = current_user()
    spot = ParkingSpot.query.filter_by(id=spot_id, owner_id=u.id).first_or_404()
    if spot.status == 'reserved':
        flash('आरक्षित सिटको स्थिति म्यानुअल रूपमा परिवर्तन गर्न सकिँदैन।', 'error')
    else:
        spot.status = 'occupied' if spot.status == 'available' else 'available'
        db.session.commit()
    return redirect(url_for('operator_spots'))


@app.route('/operator/spots/<int:spot_id>/price', methods=['POST'])
@role_required('operator')
def operator_price_spot(spot_id):
    u = current_user()
    spot = ParkingSpot.query.filter_by(id=spot_id, owner_id=u.id).first_or_404()
    try:
        spot.price = float(request.form.get('price'))
        db.session.commit()
        flash(f'{spot.code} को मूल्य रू {spot.price:,.0f}/घण्टा मा अद्यावधिक भयो।', 'success')
    except (TypeError, ValueError):
        flash('अमान्य मूल्य।', 'error')
    return redirect(url_for('operator_spots'))


@app.route('/operator/reservations')
@role_required('operator')
def operator_reservations():
    u = current_user()
    spot_ids = [s.id for s in ParkingSpot.query.filter_by(owner_id=u.id).all()]
    res = Reservation.query.filter(Reservation.spot_id.in_(spot_ids)).order_by(Reservation.created_at.desc()).all() if spot_ids else []
    return render_template('operator_reservations.html', reservations=res, active_tab='reservations')


def _get_owned_reservation(res_id, owner):
    r = Reservation.query.get_or_404(res_id)
    if r.spot.owner_id != owner.id:
        abort(403)
    return r


@app.route('/operator/reservations/<int:res_id>/approve', methods=['POST'])
@role_required('operator')
def operator_approve(res_id):
    u = current_user()
    r = _get_owned_reservation(res_id, u)
    r.status = 'approved'
    notify(r.driver_id, f'{r.spot.code} को आरक्षण {r.date}, {r.time} बजे स्वीकृत भयो। एपमा दिशा निर्देशन हेर्नुहोस्।', 'success')
    db.session.commit()
    flash('आरक्षण स्वीकृत भयो।', 'success')
    return redirect(url_for('operator_reservations'))


@app.route('/operator/reservations/<int:res_id>/reject', methods=['POST'])
@role_required('operator')
def operator_reject(res_id):
    u = current_user()
    r = _get_owned_reservation(res_id, u)
    r.status = 'rejected'
    if r.spot.status == 'reserved':
        r.spot.status = 'available'
    notify(r.driver_id, f'{r.spot.code} को आरक्षण अनुरोध अस्वीकृत गरियो।', 'warn')
    db.session.commit()
    flash('आरक्षण अस्वीकार गरियो।', 'success')
    return redirect(url_for('operator_reservations'))


@app.route('/operator/reservations/<int:res_id>/cancel', methods=['POST'])
@role_required('operator')
def operator_cancel_res(res_id):
    u = current_user()
    r = _get_owned_reservation(res_id, u)
    r.status = 'cancelled'
    if r.spot.status == 'reserved':
        r.spot.status = 'available'
    notify(r.driver_id, f'सञ्चालकले {r.spot.code} को आरक्षण रद्द गर्नुभयो।', 'warn')
    db.session.commit()
    flash('आरक्षण रद्द गरियो।', 'success')
    return redirect(url_for('operator_reservations'))


@app.route('/operator/reservations/<int:res_id>/modify', methods=['POST'])
@role_required('operator')
def operator_modify(res_id):
    u = current_user()
    r = _get_owned_reservation(res_id, u)
    r.date = request.form.get('date', r.date)
    r.time = request.form.get('time', r.time)
    notify(r.driver_id, f'{r.spot.code} को आरक्षण परिमार्जन भयो: अब {r.date}, {r.time} बजे।', 'info')
    db.session.commit()
    flash('आरक्षण परिमार्जन भयो।', 'success')
    return redirect(url_for('operator_reservations'))


@app.route('/operator/revenue')
@role_required('operator')
def operator_revenue():
    u = current_user()
    spot_ids = [s.id for s in ParkingSpot.query.filter_by(owner_id=u.id).all()]
    res_ids = [r.id for r in Reservation.query.filter(Reservation.spot_id.in_(spot_ids)).all()] if spot_ids else []
    payments = Payment.query.filter(Payment.reservation_id.in_(res_ids)).all() if res_ids else []
    total = sum(p.amount for p in payments)
    by_spot = {}
    for p in payments:
        code = p.reservation.spot.code
        by_spot[code] = by_spot.get(code, 0) + p.amount
    max_amt = max(by_spot.values()) if by_spot else 1
    return render_template('operator_revenue.html', total=total, payments=payments, by_spot=by_spot, max_amt=max_amt, active_tab='revenue')


@app.route('/operator/reports')
@role_required('operator')
def operator_reports():
    u = current_user()
    spots = ParkingSpot.query.filter_by(owner_id=u.id).all()
    occ = len([s for s in spots if s.status != 'available'])
    rate = round((occ / len(spots)) * 100) if spots else 0
    spot_ids = [s.id for s in spots]
    res = Reservation.query.filter(Reservation.spot_id.in_(spot_ids)).all() if spot_ids else []
    counts = {'pending': 0, 'approved': 0, 'rejected': 0, 'cancelled': 0, 'completed': 0}
    for r in res:
        if r.status in counts:
            counts[r.status] += 1
    reviewed = counts['approved'] + counts['completed'] + counts['rejected']
    approval_rate = round(((counts['approved'] + counts['completed']) / reviewed) * 100) if reviewed else 0
    return render_template('operator_reports.html', occ=occ, total_spots=len(spots), rate=rate,
                            total_res=len(res), approval_rate=approval_rate, counts=counts, active_tab='reports')


# ----------------------------------------------------------------------
# प्रशासक मार्गहरू (Admin routes) — R1-R4
# ----------------------------------------------------------------------
@app.route('/admin/users')
@role_required('admin')
def admin_users():
    users = User.query.order_by(User.role, User.name).all()
    return render_template('admin_users.html', users=users, active_tab='users')


@app.route('/admin/users/add', methods=['GET', 'POST'])
@role_required('admin')
def admin_add_user():
    if request.method == 'GET':
        return render_template('admin_add_user.html', active_tab='users')
    email = request.form.get('email', '').strip().lower()
    if User.query.filter(db.func.lower(User.email) == email).first():
        flash('यो इमेल पहिले नै प्रयोगमा छ।', 'error')
        return redirect(url_for('admin_users'))
    role = request.form.get('role', 'driver')
    u = User(name=request.form.get('name'), email=email, role=role,
              lot_name=request.form.get('lotName') if role == 'operator' else None, active=True)
    u.set_password(request.form.get('password') or 'changeme123')
    db.session.add(u)
    db.session.commit()
    flash('प्रयोगकर्ता खाता सिर्जना भयो।', 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/users/<int:user_id>/toggle', methods=['POST'])
@role_required('admin')
def admin_toggle_user(user_id):
    u = User.query.get_or_404(user_id)
    me = current_user()
    if u.id == me.id:
        flash('तपाईं आफ्नै खाता निष्क्रिय गर्न सक्नुहुन्न।', 'error')
        return redirect(url_for('admin_users'))
    if u.active and u.role == 'admin':
        other_active_admins = User.query.filter(User.role == 'admin', User.active == True, User.id != u.id).count()
        if other_active_admins == 0:
            flash('अन्तिम सक्रिय प्रशासक खाता निष्क्रिय गर्न सकिँदैन।', 'error')
            return redirect(url_for('admin_users'))
    u.active = not u.active
    db.session.commit()
    flash(f'{u.name} {"सक्रिय" if u.active else "निष्क्रिय"} गरियो।', 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/config', methods=['GET', 'POST'])
@role_required('admin')
def admin_config():
    cfg = Config.query.first()
    if request.method == 'POST':
        cfg.default_price = float(request.form.get('defaultPrice') or cfg.default_price)
        cfg.geofence_radius = int(request.form.get('geofenceRadius') or cfg.geofence_radius)
        cfg.currency = request.form.get('currency') or cfg.currency
        db.session.commit()
        flash('प्रणाली कन्फिगरेसन सुरक्षित गरियो।', 'success')
        return redirect(url_for('admin_config'))
    return render_template('admin_config.html', cfg=cfg, active_tab='config')


@app.route('/admin/access')
@role_required('admin')
def admin_access():
    users = User.query.order_by(User.role, User.name).all()
    perms = {
        'driver': ['सिट खोज्ने', 'पार्किंग आरक्षण गर्ने', 'आफ्नो आरक्षण हेर्ने', 'भुक्तानी गर्ने'],
        'operator': ['आफ्नो लटका सिटहरू व्यवस्थापन गर्ने', 'आरक्षण स्वीकृत/परिमार्जन/रद्द गर्ने', 'आफ्नो लटको आम्दानी र प्रतिवेदन हेर्ने'],
        'admin': ['पूर्ण प्रयोगकर्ता व्यवस्थापन', 'प्रणाली कन्फिगरेसन', 'पहुँच नियन्त्रण', 'सबै डाटा हेर्ने'],
    }
    return render_template('admin_access.html', users=users, perms=perms, active_tab='access')


@app.route('/admin/access/<int:user_id>/role', methods=['POST'])
@role_required('admin')
def admin_change_role(user_id):
    u = User.query.get_or_404(user_id)
    u.role = request.form.get('role', u.role)
    db.session.commit()
    flash(f"{u.name} को भूमिका {ROLE_LABEL.get(u.role, u.role)} मा परिवर्तन भयो।", 'success')
    return redirect(url_for('admin_access'))


# ----------------------------------------------------------------------
# सिड डाटा (नेपाली सन्दर्भ: काठमाडौं, ललितपुर, त्रिभुवन विमानस्थल)
# ----------------------------------------------------------------------
def seed():
    db.create_all()
    if Config.query.first() is None:
        db.session.add(Config(default_price=80.0, geofence_radius=500, currency='NPR'))

    if User.query.first() is None:
        admin = User(name='सरिता श्रेष्ठ', email='admin@parkflow.com.np', role='admin', active=True)
        admin.set_password('admin123')
        op1 = User(name='विनोद गुरुङ', email='operator@parkflow.com.np', role='operator', lot_name='ठमेल पार्किंग', active=True)
        op1.set_password('operator123')
        op2 = User(name='सुनिता तामाङ', email='operator2@parkflow.com.np', role='operator', lot_name='पाटन गेट पार्किंग', active=True)
        op2.set_password('operator123')
        driver = User(name='आनन्द राई', email='driver@parkflow.com.np', role='driver',
                       vehicle='हुन्डाई सान्ट्रो · बा २ च १२३४', phone='+९७७ ९८XXXXXXXX', active=True)
        driver.set_password('driver123')
        db.session.add_all([admin, op1, op2, driver])
        db.session.flush()

        spots = [
            ParkingSpot(code='T-01', lot='ठमेल पार्किंग', location='ठमेल मार्ग, काठमाडौं', price=80, status='available', owner_id=op1.id),
            ParkingSpot(code='T-02', lot='ठमेल पार्किंग', location='ठमेल मार्ग, काठमाडौं', price=80, status='occupied', owner_id=op1.id),
            ParkingSpot(code='T-07', lot='ठमेल पार्किंग', location='चाकुपाट, काठमाडौं', price=70, status='available', owner_id=op1.id),
            ParkingSpot(code='T-08', lot='ठमेल पार्किंग', location='चाकुपाट, काठमाडौं', price=70, status='available', owner_id=op1.id),
            ParkingSpot(code='P-11', lot='पाटन गेट पार्किंग', location='पाटन दरबार क्षेत्र, ललितपुर', price=60, status='available', owner_id=op2.id),
            ParkingSpot(code='P-12', lot='पाटन गेट पार्किंग', location='पाटन दरबार क्षेत्र, ललितपुर', price=60, status='occupied', owner_id=op2.id),
            ParkingSpot(code='P-14', lot='पाटन गेट पार्किंग', location='कुमारीपाटी, ललितपुर', price=65, status='available', owner_id=op2.id),
            ParkingSpot(code='A-03', lot='विमानस्थल पार्किंग', location='त्रिभुवन अन्तर्राष्ट्रिय विमानस्थल, टर्मिनल भवन', price=150, status='available', owner_id=op1.id),
            ParkingSpot(code='A-06', lot='विमानस्थल पार्किंग', location='त्रिभुवन अन्तर्राष्ट्रिय विमानस्थल, टर्मिनल भवन', price=150, status='available', owner_id=op1.id),
        ]
        db.session.add_all(spots)

    db.session.commit()


with app.app_context():
    seed()


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
