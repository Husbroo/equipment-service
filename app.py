from flask import Flask, render_template, render_template_string, request, redirect, url_for, send_file, session, make_response
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import sqlite3
import qrcode
from io import BytesIO
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)
app.secret_key = 'supersecretkey123'  # Смени это на свой секретный ключ позже!

# Настройка логина
login_manager = LoginManager(app)
login_manager.login_view = 'login'

class User(UserMixin):
    def __init__(self, id):
        self.id = id

@login_manager.user_loader
def load_user(user_id):
    return User(user_id)

# Инициализация БД
def init_db():
    conn = sqlite3.connect('equipment.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT, password TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS equipment 
                 (id INTEGER PRIMARY KEY, model TEXT, serial TEXT, description TEXT, manual_path TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS repairs 
                 (id INTEGER PRIMARY KEY, equip_id INTEGER, date TEXT, description TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS checklists 
                 (id INTEGER PRIMARY KEY, equip_id INTEGER, items TEXT)''')
    hashed = generate_password_hash('password')
    c.execute("INSERT OR IGNORE INTO users (id, username, password) VALUES (1, 'admin', ?)", (hashed,))
    conn.commit()
    conn.close()

init_db()

# Логин
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('equipment.db')
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=?", (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user[2], password):
            login_user(User(user[0]))
            return redirect(url_for('admin'))
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    </head>
    <body class="container">
        <h1>Вход</h1>
        <form method="post">
            <div class="mb-3">
                <label>Логин</label>
                <input class="form-control" name="username">
            </div>
            <div class="mb-3">
                <label>Пароль</label>
                <input type="password" class="form-control" name="password">
            </div>
            <input type="submit" class="btn btn-primary" value="Войти">
        </form>
    </body>
    </html>
    ''')

# Логаут
@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# Админ-панель
@app.route('/admin', methods=['GET', 'POST'])
@login_required
def admin():
    conn = sqlite3.connect('equipment.db')
    c = conn.cursor()
    if request.method == 'POST':
        model = request.form['model']
        serial = request.form['serial']
        description = request.form['description']
        manual_path = request.form['manual_path']
        c.execute("INSERT INTO equipment (model, serial, description, manual_path) VALUES (?, ?, ?, ?)", 
                  (model, serial, description, manual_path))
        equip_id = c.lastrowid
        items = '["Проверить питание", "Очистить фильтры", "Тест работы"]'
        c.execute("INSERT INTO checklists (equip_id, items) VALUES (?, ?)", (equip_id, items))
        conn.commit()
    c.execute("SELECT * FROM equipment")
    equipments = c.fetchall()
    conn.close()
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    </head>
    <body class="container">
        <h1>Админ-панель</h1>
        <form method="post">
            <div class="mb-3">
                <label>Модель</label>
                <input class="form-control" name="model">
            </div>
            <div class="mb-3">
                <label>Серийный номер</label>
                <input class="form-control" name="serial">
            </div>
            <div class="mb-3">
                <label>Описание</label>
                <input class="form-control" name="description">
            </div>
            <div class="mb-3">
                <label>Ссылка на инструкцию (PDF)</label>
                <input class="form-control" name="manual_path">
            </div>
            <input type="submit" class="btn btn-primary" value="Добавить оборудование">
        </form>
        <h2>Список оборудования</h2>
        <ul class="list-group">
        {% for eq in equipments %}
            <li class="list-group-item">
                ID: {{ eq[0] }} - {{ eq[1] }} ({{ eq[2] }}) 
                <a href="{{ url_for('generate_qr', equip_id=eq[0]) }}" class="btn btn-sm btn-secondary">QR</a>
                <a href="{{ url_for('edit_repairs', equip_id=eq[0]) }}" class="btn btn-sm btn-secondary">Журнал</a>
                <a href="{{ url_for('edit_checklist', equip_id=eq[0]) }}" class="btn btn-sm btn-secondary">Чек-лист</a>
            </li>
        {% endfor %}
        </ul>
        <a href="{{ url_for('logout') }}" class="btn btn-danger mt-3">Выйти</a>
    </body>
    </html>
    ''', equipments=equipments)

# QR-код
@app.route('/qr/<int:equip_id>')
@login_required
def generate_qr(equip_id):
    url = url_for('equipment', equip_id=equip_id, _external=True)
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = BytesIO()
    img.save(buf)
    buf.seek(0)
    return send_file(buf, mimetype='image/png')

# Страница оборудования
@app.route('/equipment/<int:equip_id>')
def equipment(equip_id):
    conn = sqlite3.connect('equipment.db')
    c = conn.cursor()
    c.execute("SELECT * FROM equipment WHERE id=?", (equip_id,))
    eq = c.fetchone()
    c.execute("SELECT date, description FROM repairs WHERE equip_id=?", (equip_id,))
    repairs = c.fetchall()
    c.execute("SELECT items FROM checklists WHERE equip_id=?", (equip_id,))
    checklist = c.fetchone()
    checklist_items = eval(checklist[0]) if checklist else []
    conn.close()
    if not eq:
        return "Оборудование не найдено"
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
        <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/js/bootstrap.bundle.min.js"></script>
        <meta name="viewport" content="width=device-width, initial-scale=1">
    </head>
    <body class="container">
        <h1>{{ eq[1] }} (Серийный: {{ eq[2] }})</h1>
        <p>{{ eq[3] }}</p>
        <a href="{{ eq[4] }}" download class="btn btn-primary">Скачать инструкцию</a>
        <ul class="nav nav-tabs mt-3">
            <li class="nav-item"><a class="nav-link active" data-bs-toggle="tab" href="#repairs">Журнал ремонтов</a></li>
            <li class="nav-item"><a class="nav-link" data-bs-toggle="tab" href="#checklist">Техобслуживание</a></li>
        </ul>
        <div class="tab-content mt-3">
            <div id="repairs" class="tab-pane active">
                <table class="table">
                    <tr><th>Дата</th><th>Описание</th></tr>
                    {% for r in repairs %}
                        <tr><td>{{ r[0] }}</td><td>{{ r[1] }}</td></tr>
                    {% endfor %}
                </table>
            </div>
            <div id="checklist" class="tab-pane">
                <ul class="list-group">
                    {% for item in checklist_items %}
                        <li class="list-group-item">{{ item }}</li>
                    {% endfor %}
                </ul>
            </div>
        </div>
    </body>
    </html>
    ''', eq=eq, repairs=repairs, checklist_items=checklist_items)

# Редактирование журнала
@app.route('/edit_repairs/<int:equip_id>', methods=['GET', 'POST'])
@login_required
def edit_repairs(equip_id):
    conn = sqlite3.connect('equipment.db')
    c = conn.cursor()
    if request.method == 'POST':
        date = request.form['date']
        desc = request.form['description']
        c.execute("INSERT INTO repairs (equip_id, date, description) VALUES (?, ?, ?)", (equip_id, date, desc))
        conn.commit()
    c.execute("SELECT * FROM repairs WHERE equip_id=?", (equip_id,))
    repairs = c.fetchall()
    conn.close()
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    </head>
    <body class="container">
        <h1>Журнал ремонтов для ID {{ equip_id }}</h1>
        <form method="post">
            <div class="mb-3">
                <label>Дата</label>
                <input type="date" class="form-control" name="date">
            </div>
            <div class="mb-3">
                <label>Описание</label>
                <textarea class="form-control" name="description"></textarea>
            </div>
            <input type="submit" class="btn btn-primary" value="Добавить запись">
        </form>
        <table class="table mt-3">
            <tr><th>Дата</th><th>Описание</th></tr>
            {% for r in repairs %}
                <tr><td>{{ r[2] }}</td><td>{{ r[3] }}</td></tr>
            {% endfor %}
        </table>
        <a href="{{ url_for('admin') }}" class="btn btn-secondary">Назад</a>
    </body>
    </html>
    ''', equip_id=equip_id, repairs=repairs)

# Редактирование чек-листа
@app.route('/edit_checklist/<int:equip_id>', methods=['GET', 'POST'])
@login_required
def edit_checklist(equip_id):
    conn = sqlite3.connect('equipment.db')
    c = conn.cursor()
    if request.method == 'POST':
        items = request.form['items']
        items_json = str([item.strip() for item in items.split(',')])
        c.execute("UPDATE checklists SET items=? WHERE equip_id=?", (items_json, equip_id))
        conn.commit()
    c.execute("SELECT items FROM checklists WHERE equip_id=?", (equip_id,))
    items = c.fetchone()
    current_items = items[0] if items else '[]'
    conn.close()
    return render_template_string('''
    <!DOCTYPE html>
    <html>
    <head>
        <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
    </head>
    <body class="container">
        <h1>Чек-лист для ID {{ equip_id }}</h1>
        <form method="post">
            <div class="mb-3">
                <label>Пункты (через запятую)</label>
                <input class="form-control" name="items" value="{{ current_items.replace('[', '').replace(']', '').replace('\"', '') }}">
            </div>
            <input type="submit" class="btn btn-primary" value="Сохранить">
        </form>
        <a href="{{ url_for('admin') }}" class="btn btn-secondary mt-3">Назад</a>
    </body>
    </html>
    ''', equip_id=equip_id, current_items=current_items)

if __name__ == '__main__':

    port = int(os.getenv('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
