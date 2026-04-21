from flask import Flask, render_template, render_template_string, request, session, redirect, url_for, flash
import sqlite3 as sq
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import timedelta
import os

app = Flask(__name__)
app.secret_key = "my_secret_key_123"

# إعدادات رفع الملفات
UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

# التأكد من وجود مجلد الرفع
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# إعدادات الجلسة
app.permanent_session_lifetime = timedelta(days=30)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# ================= DATABASE =================
def connect_db():
    return sq.connect('users.db')

def create_table():
    conn = connect_db()
    cursor = conn.cursor()
    
    # إنشاء الجدول الأساسي إذا لم يكن موجوداً
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT,
            last_name TEXT,
            email TEXT UNIQUE,
            password TEXT
        )
    ''')
    
    # إضافة الأعمدة الجديدة إذا لم تكن موجودة
    cursor.execute("PRAGMA table_info(users)")
    existing_columns = [col[1] for col in cursor.fetchall()]
    
    if 'is_admin' not in existing_columns:
        cursor.execute('ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0')
        print("Added column is_admin")
    if 'is_active' not in existing_columns:
        cursor.execute('ALTER TABLE users ADD COLUMN is_active BOOLEAN DEFAULT 1')
        print("Added column is_active")
    if 'profile_picture' not in existing_columns:
        cursor.execute('ALTER TABLE users ADD COLUMN profile_picture TEXT DEFAULT "default.png"')
        print("Added column profile_picture")
    
    conn.commit()
    conn.close()

def init_admin():
    """إنشاء حساب المدير إذا لم يكن موجوداً"""
    conn = connect_db()
    cursor = conn.cursor()
    admin_email = "maro20099@gmail.com"
    admin_password = "55555"
    cursor.execute("SELECT id, is_admin FROM users WHERE email = ?", (admin_email,))
    admin_exists = cursor.fetchone()
    if not admin_exists:
        hashed_pw = generate_password_hash(admin_password)
        cursor.execute('''
            INSERT INTO users (first_name, last_name, email, password, is_admin, is_active, profile_picture)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', ("Admin", "User", admin_email, hashed_pw, 1, 1, "admin.png"))
        conn.commit()
        print("Admin account created")
    else:
        # التأكد من أن هذا الحساب أصبح مديراً ونشطاً
        cursor.execute("UPDATE users SET is_admin = 1, is_active = 1 WHERE email = ?", (admin_email,))
        conn.commit()
        print("Admin permissions updated")
    conn.close()

# تهيئة قاعدة البيانات والمدير
create_table()
init_admin()

# ================= دوال مساعدة =================
def login_required():
    if 'user' not in session:
        return redirect(url_for('home'))
    return None

def admin_required():
    """التحقق من أن المستخدم مدير"""
    if 'user' not in session:
        return redirect(url_for('home'))
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT is_admin FROM users WHERE email = ?", (session['user'],))
    row = cursor.fetchone()
    conn.close()
    if not row or not row[0]:
        flash("This page is for admin only", "danger")
        return redirect(url_for('dashboard'))
    return None

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ================= HTML (صفحة تسجيل الدخول) =================
# تأكد من وجود ملف index.html في نفس المجلد
try:
    HTML = open('index.html', encoding='utf-8').read()
except FileNotFoundError:
    HTML = '''
    <!DOCTYPE html>
    <html dir="rtl">
    <head><meta charset="UTF-8"><title>تسجيل الدخول</title></head>
    <body>
        <h1>نظام تسجيل الدخول</h1>
        <form method="POST">
            <input type="email" name="username_login" placeholder="البريد الإلكتروني" required>
            <input type="password" name="password_login" placeholder="كلمة المرور" required>
            <button type="submit" name="action" value="login">دخول</button>
        </form>
        <hr>
        <form method="POST">
            <input type="text" name="firstname_signup" placeholder="الاسم الأول" required>
            <input type="text" name="lastname_signup" placeholder="اسم العائلة" required>
            <input type="email" name="signup_email" placeholder="البريد الإلكتروني" required>
            <input type="password" name="password_signup" placeholder="كلمة المرور" required>
            <input type="password" name="password_confirm" placeholder="تأكيد كلمة المرور" required>
            <button type="submit" name="action" value="signup">إنشاء حساب</button>
        </form>
        {% if login_msg %}<p>{{ login_msg }}</p>{% endif %}
        {% if signup_msg %}<p>{{ signup_msg }}</p>{% endif %}
    </body>
    </html>
    '''

# ================= الصفحة الرئيسية (تسجيل الدخول / إنشاء حساب) =================
@app.route('/', methods=['GET', 'POST'])
def home():
    if 'user' in session:
        return redirect(url_for('dashboard'))

    login_msg = ""
    signup_msg = ""
    login_type = ""
    signup_type = ""
    view = "login"

    conn = connect_db()
    cursor = conn.cursor()

    if request.method == 'POST':
        action = request.form.get('action')

        # تسجيل الدخول
        if action == 'login':
            email = request.form['username_login']
            password = request.form['password_login']

            cursor.execute('SELECT password, is_active, is_admin FROM users WHERE email = ?', (email,))
            user = cursor.fetchone()

            if not user or not check_password_hash(user[0], password):
                login_msg = "بيانات الدخول غير صحيحة"
                login_type = "error"
            elif not user[1]:  # is_active == 0
                login_msg = "حسابك معطل. تواصل مع المدير."
                login_type = "error"
            else:
                session.permanent = True
                session['user'] = email
                conn.close()
                return redirect(url_for('dashboard'))

        # إنشاء حساب جديد
        elif action == 'signup':
            view = "signup"
            first_name = request.form['firstname_signup']
            last_name = request.form['lastname_signup']
            email = request.form['signup_email']
            password_signup = request.form['password_signup']
            confirm_password = request.form['password_confirm']

            if password_signup != confirm_password:
                signup_msg = "كلمة المرور غير متطابقة"
                signup_type = "error"
            else:
                try:
                    hashed_password = generate_password_hash(password_signup)
                    cursor.execute('''
                        INSERT INTO users (first_name, last_name, email, password, is_admin, is_active)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (first_name, last_name, email, hashed_password, 0, 1))
                    conn.commit()
                    signup_msg = "تم إنشاء الحساب بنجاح. سجل دخولك الآن"
                    signup_type = "success"
                except sq.IntegrityError:
                    signup_msg = "هذا الإيميل مستخدم بالفعل"
                    signup_type = "error"

    conn.close()
    return render_template_string(HTML, login_msg=login_msg, signup_msg=signup_msg,
                                login_type=login_type, signup_type=signup_type, view=view)

# ================= لوحة التحكم الرئيسية =================
@app.route('/home')
def dashboard():
    check = login_required()
    if check:
        return check
    # تأكد من وجود ملف page2.html في مجلد templates
    try:
        return render_template('page2.html', user=session['user'])
    except:
        return f"<h1>مرحباً {session['user']}</h1><a href='/account'>حسابي</a> | <a href='/logout'>خروج</a>"

@app.route('/about')
def about():
    check = login_required()
    if check:
        return check
    try:
        return render_template('about.html', user=session['user'])
    except:
        return "<h1>عن الموقع</h1><p>منصة متكاملة مع لوحة إدارة.</p>"

# ================= صفحة البروفايل (account.html) =================
@app.route('/account', methods=['GET', 'POST'])
def account():
    check = login_required()
    if check:
        return check

    conn = connect_db()
    cursor = conn.cursor()
    email = session['user']

    # جلب بيانات المستخدم
    cursor.execute("SELECT id, first_name, last_name, email, profile_picture FROM users WHERE email = ?", (email,))
    user_data = cursor.fetchone()
    if not user_data:
        conn.close()
        return redirect('/logout')
    user_id, first_name, last_name, user_email, profile_pic = user_data

    msg = ""
    msg_type = ""

    if request.method == 'POST':
        # تحديث البيانات الشخصية
        if 'update_profile' in request.form:
            new_first = request.form['first_name']
            new_last = request.form['last_name']
            new_email = request.form['email']

            # التحقق من أن الإيميل الجديد غير مستخدم من قبل شخص آخر
            cursor.execute("SELECT id FROM users WHERE email = ? AND id != ?", (new_email, user_id))
            if cursor.fetchone():
                msg = "هذا الإيميل مستخدم من قبل حساب آخر"
                msg_type = "danger"
            else:
                cursor.execute("UPDATE users SET first_name = ?, last_name = ?, email = ? WHERE id = ?",
                            (new_first, new_last, new_email, user_id))
                conn.commit()
                session['user'] = new_email  # تحديث الجلسة
                msg = "تم تحديث البيانات بنجاح"
                msg_type = "success"

        # رفع صورة جديدة
        elif 'upload_picture' in request.files:
            file = request.files['upload_picture']
            if file and allowed_file(file.filename):
                filename = secure_filename(f"user_{user_id}_{file.filename}")
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                cursor.execute("UPDATE users SET profile_picture = ? WHERE id = ?", (filename, user_id))
                conn.commit()
                msg = "تم تحديث الصورة بنجاح"
                msg_type = "success"
                profile_pic = filename
            else:
                msg = "الملف غير مدعوم (استخدم PNG, JPG, JPEG, GIF)"
                msg_type = "danger"

    conn.close()
    
    # تأكد من وجود ملف account.html
    try:
        return render_template('account.html', user=session['user'],
                            first_name=first_name, last_name=last_name,
                            email=user_email, profile_pic=profile_pic,
                            msg=msg, msg_type=msg_type)
    except:
        # عرض صفحة بسيطة بديلة إذا لم يكن الملف موجوداً
        return f'''
        <!DOCTYPE html>
        <html dir="rtl">
        <head><meta charset="UTF-8"><title>البروفايل</title></head>
        <body>
            <h1>البروفايل الشخصي</h1>
            <p>الاسم: {first_name} {last_name}</p>
            <p>البريد: {user_email}</p>
            <p>الصورة: {profile_pic}</p>
            <a href="/admin">لوحة الإدارة (للمدير فقط)</a> | <a href="/logout">خروج</a>
        </body>
        </html>
        '''

# ================= لوحة تحكم المدير =================
@app.route('/admin')
def admin_panel():
    check_admin = admin_required()
    if check_admin:
        return check_admin

    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, first_name, last_name, email, is_admin, is_active, profile_picture FROM users ORDER BY id")
    users = cursor.fetchall()
    conn.close()
    
    try:
        return render_template('admin.html', users=users, admin_email=session['user'])
    except:
        # عرض جدول بسيط إذا لم يكن ملف admin.html موجوداً
        html = '<h1>لوحة تحكم المدير</h1><table border="1">'
        html += '<tr><th>ID</th><th>الاسم</th><th>البريد</th><th>مدير</th><th>نشط</th><th>إجراءات</th></tr>'
        for u in users:
            html += f'<tr><td>{u[0]}</td><td>{u[1]} {u[2]}</td><td>{u[3]}</td><td>{"نعم" if u[4] else "لا"}</td><td>{"نعم" if u[5] else "لا"}</td>'
            html += f'<td><a href="/admin/edit_user/{u[0]}">تعديل</a> | <a href="/admin/toggle_active/{u[0]}" onclick="return confirm(\'تغيير الحالة?\')">تعطيل/تفعيل</a>'
            if not (u[4] and u[3] == 'maro20099@gmail.com'):
                html += f' | <a href="/admin/delete_user/{u[0]}" onclick="return confirm(\'حذف?\')">حذف</a>'
            html += '</td></tr>'
        html += '</table><br><a href="/account">رجوع</a>'
        return html

# ================= تعديل مستخدم (للمدير) =================
@app.route('/admin/edit_user/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    check_admin = admin_required()
    if check_admin:
        return check_admin

    conn = connect_db()
    cursor = conn.cursor()
    if request.method == 'POST':
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        email = request.form['email']
        is_admin = 1 if 'is_admin' in request.form else 0
        is_active = 1 if 'is_active' in request.form else 0
        cursor.execute('''
            UPDATE users SET first_name=?, last_name=?, email=?, is_admin=?, is_active=?
            WHERE id=?
        ''', (first_name, last_name, email, is_admin, is_active, user_id))
        conn.commit()
        flash("User data updated", "success")
        conn.close()
        return redirect(url_for('admin_panel'))

    cursor.execute("SELECT id, first_name, last_name, email, is_admin, is_active FROM users WHERE id=?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    if not user:
        flash("User not found", "danger")
        return redirect(url_for('admin_panel'))
    
    try:
        return render_template('edit_user.html', user=user)
    except:
        # نموذج بسيط بديل
        return f'''
        <form method="POST">
            First name: <input name="first_name" value="{user[1]}"><br>
            Last name: <input name="last_name" value="{user[2]}"><br>
            Email: <input name="email" value="{user[3]}"><br>
            Admin: <input type="checkbox" name="is_admin" {'checked' if user[4] else ''}><br>
            Active: <input type="checkbox" name="is_active" {'checked' if user[5] else ''}><br>
            <button type="submit">Save</button>
        </form>
        '''

# ================= حذف مستخدم (للمدير) =================
@app.route('/admin/delete_user/<int:user_id>')
def delete_user(user_id):
    check_admin = admin_required()
    if check_admin:
        return check_admin

    conn = connect_db()
    cursor = conn.cursor()
    # منع حذف المدير الرئيسي
    cursor.execute("SELECT email, is_admin FROM users WHERE id=?", (user_id,))
    user = cursor.fetchone()
    if user and user[1] == 1 and user[0] == "maro20099@gmail.com":
        flash("Cannot delete main admin", "danger")
    else:
        cursor.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.commit()
        flash("User deleted", "success")
    conn.close()
    return redirect(url_for('admin_panel'))

# ================= تفعيل / تعطيل مستخدم (للمدير) =================
@app.route('/admin/toggle_active/<int:user_id>')
def toggle_active(user_id):
    check_admin = admin_required()
    if check_admin:
        return check_admin

    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT is_active FROM users WHERE id=?", (user_id,))
    row = cursor.fetchone()
    if row:
        new_status = 0 if row[0] else 1
        cursor.execute("UPDATE users SET is_active=? WHERE id=?", (new_status, user_id))
        conn.commit()
        flash(f"Account {'activated' if new_status else 'deactivated'}", "success")
    conn.close()
    return redirect(url_for('admin_panel'))



# ================= تسجيل الخروج =================
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# ================= تشغيل التطبيق =================
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)