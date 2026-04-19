import os
import secrets
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from config import Config
from models import db, User, AccessToken, AccessLog, SystemState
from face_utils import get_face_encoding, verify_face
import numpy as np

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

# Create tables and default admin if not exists
with app.app_context():
    db.create_all()
    # Create default admin if none exists
    if not User.query.filter_by(role='admin').first():
        dummy_encoding = np.zeros(128)
        admin = User(name='Admin', role='admin', is_active=True)
        admin.set_encoding(dummy_encoding)
        db.session.add(admin)
        db.session.commit()
    
    # Initialize system state
    if not SystemState.query.filter_by(key='owner_deceased').first():
        state = SystemState(key='owner_deceased', value='false')
        db.session.add(state)
        db.session.commit()

# ------------------- Helper Functions -------------------
def log_action(user_id, action, success, details=""):
    log = AccessLog(user_id=user_id, action=action, success=success, details=details)
    db.session.add(log)
    db.session.commit()

def get_all_encodings():
    users = User.query.filter_by(is_active=True).all()
    encodings = []
    user_info = []  # list of (id, name, role)
    for u in users:
        encodings.append(u.get_encoding())
        user_info.append((u.id, u.name, u.role))
    return encodings, user_info

# ------------------- Routes -------------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        role = request.form.get('role')   # 'owner' or 'nominee'
        image_file = request.files.get('face_image')
        if not image_file:
            return jsonify({'error': 'No image provided'}), 400
        
        img_bytes = image_file.read()
        encoding = get_face_encoding(img_bytes)
        if encoding is None:
            return jsonify({'error': 'No face or multiple faces detected'}), 400
        
        # Check if owner already exists
        if role == 'owner' and User.query.filter_by(role='owner').first():
            return jsonify({'error': 'Primary owner already registered'}), 400
        
        # For nominees, max 2
        if role == 'nominee':
            nominee_count = User.query.filter_by(role='nominee').count()
            if nominee_count >= 2:
                return jsonify({'error': 'Maximum 2 nominees allowed'}), 400
        
        new_user = User(name=name, role=role)
        new_user.set_encoding(encoding)
        db.session.add(new_user)
        db.session.commit()
        log_action(new_user.id, 'register', True, f'{role} registered')
        return jsonify({'success': True, 'message': f'{role} {name} registered successfully'})
    
    return render_template('register.html')

@app.route('/verify', methods=['POST'])
def verify():
    if 'image' not in request.files:
        return jsonify({'error': 'No image'}), 400
    
    img_bytes = request.files['image'].read()
    unknown_encoding = get_face_encoding(img_bytes)
    if unknown_encoding is None:
        return jsonify({'access': False, 'reason': 'No face or multiple faces detected'})
    
    encodings, user_infos = get_all_encodings()
    if not encodings:
        return jsonify({'access': False, 'reason': 'No registered users'})
    
    match_found, idx = verify_face(encodings, unknown_encoding)
    if not match_found:
        log_action(None, 'verify', False, 'Unknown face')
        return jsonify({'access': False, 'reason': 'Face not recognized'})
    
    user_id, user_name, user_role = user_infos[idx]
    
    owner_deceased = SystemState.query.filter_by(key='owner_deceased').first().value == 'true'
    
    if user_role == 'owner':
        if owner_deceased:
            return jsonify({'access': False, 'reason': 'Owner is deceased. Contact admin.'})
        log_action(user_id, 'verify', True, 'Owner access granted')
        return jsonify({'access': True, 'role': 'owner', 'name': user_name})
    
    elif user_role == 'nominee':
        token_code = request.form.get('token_code', '')
        if not token_code:
            return jsonify({'access': False, 'reason': 'Nominees must provide a token'})
        
        token = AccessToken.query.filter_by(token_code=token_code, nominee_id=user_id, used=False).first()
        if not token:
            log_action(user_id, 'verify', False, 'Invalid token')
            return jsonify({'access': False, 'reason': 'Invalid token'})
        
        if token.expiry < datetime.utcnow():
            log_action(user_id, 'verify', False, 'Expired token')
            return jsonify({'access': False, 'reason': 'Token expired'})
        
        token.used = True
        db.session.commit()
        log_action(user_id, 'verify', True, 'Nominee access with token')
        return jsonify({'access': True, 'role': 'nominee', 'name': user_name})
    
    elif user_role == 'admin':
        log_action(user_id, 'verify', True, 'Admin access')
        return jsonify({'access': True, 'role': 'admin', 'name': user_name})
    
    return jsonify({'access': False, 'reason': 'Unknown role'})

@app.route('/generate_token', methods=['POST'])
def generate_token():
    if 'image' not in request.files:
        return jsonify({'error': 'Owner face image required'}), 400
    
    img_bytes = request.files['image'].read()
    encoding = get_face_encoding(img_bytes)
    if encoding is None:
        return jsonify({'error': 'Could not detect owner face'}), 400
    
    owner = User.query.filter_by(role='owner').first()
    if not owner:
        return jsonify({'error': 'No owner registered'}), 400
    
    match = verify_face([owner.get_encoding()], encoding)[0]
    if not match:
        return jsonify({'error': 'Face does not match owner'}), 403
    
    nominee_id = request.form.get('nominee_id')
    if not nominee_id:
        return jsonify({'error': 'Nominee ID required'}), 400
    
    nominee = User.query.filter_by(id=nominee_id, role='nominee').first()
    if not nominee:
        return jsonify({'error': 'Invalid nominee'}), 400
    
    token_code = secrets.token_urlsafe(16)
    expiry = datetime.utcnow() + timedelta(seconds=app.config.get('TOKEN_EXPIRY_SECONDS', 300))
    token = AccessToken(token_code=token_code, nominee_id=nominee.id, expiry=expiry)
    db.session.add(token)
    db.session.commit()
    log_action(owner.id, 'token_grant', True, f'Token for {nominee.name}')
    
    return jsonify({'token': token_code, 'expiry': expiry.isoformat()})

@app.route('/admin', methods=['GET', 'POST'])
def admin_panel():
    if request.method == 'POST':
        password = request.form.get('password')
        if password == 'admin123':
            session['admin_auth'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            return render_template('admin.html', error='Wrong password')
    return render_template('admin.html')

@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin_auth'):
        return redirect(url_for('admin_panel'))
    users = User.query.all()
    logs = AccessLog.query.order_by(AccessLog.timestamp.desc()).limit(50).all()
    owner_deceased = SystemState.query.filter_by(key='owner_deceased').first().value == 'true'
    return render_template('admin_dashboard.html', users=users, logs=logs, owner_deceased=owner_deceased)

@app.route('/admin/set_deceased', methods=['POST'])
def set_deceased():
    if not session.get('admin_auth'):
        return jsonify({'error': 'Unauthorized'}), 403
    state = SystemState.query.filter_by(key='owner_deceased').first()
    state.value = 'true'
    db.session.commit()
    log_action(None, 'admin_override', True, 'Owner marked deceased')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reset_system', methods=['POST'])
def reset_system():
    if not session.get('admin_auth'):
        return jsonify({'error': 'Unauthorized'}), 403
    User.query.filter(User.role != 'admin').delete()
    AccessToken.query.delete()
    AccessLog.query.delete()
    state = SystemState.query.filter_by(key='owner_deceased').first()
    state.value = 'false'
    db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/logs')
def view_logs():
    logs = AccessLog.query.order_by(AccessLog.timestamp.desc()).limit(100).all()
    return render_template('logs.html', logs=logs)

@app.route('/token_gen')
def token_gen():
    return render_template('token_gen.html')

@app.route('/get_nominees')
def get_nominees():
    nominees = User.query.filter_by(role='nominee', is_active=True).all()
    return jsonify([{'id': n.id, 'name': n.name} for n in nominees])

if __name__ == '__main__':
    app.run(debug=True)