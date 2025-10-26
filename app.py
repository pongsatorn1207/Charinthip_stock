#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, time
from datetime import timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_login import LoginManager, login_user, login_required, logout_user, UserMixin, current_user
from sqlalchemy import create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy import String, Integer, DECIMAL
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- CONFIG ----------------
DB_USER = "root"       # ใส่ของคุณเองถ้าตั้งรหัส
DB_PASSWORD = ""       # ถ้ามีรหัส MySQL ให้ใส่
DB_HOST = "127.0.0.1"
DB_NAME = "charinthip_db"
DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}?charset=utf8mb4"

app = Flask(__name__)
app.secret_key = "charinthip-secret"
app.permanent_session_lifetime = timedelta(hours=6)

# อัปโหลดรูป
UPLOAD_FOLDER = "static/uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ---------------- DATABASE ----------------
engine = create_engine(DATABASE_URL, echo=False, pool_recycle=3600)

class Base(DeclarativeBase):
    pass

class User(Base, UserMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user")  # admin / user

    def set_password(self, raw_password): self.password_hash = generate_password_hash(raw_password)
    def check_password(self, raw_password): return check_password_hash(self.password_hash, raw_password)

class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[int] = mapped_column(Integer)
    price: Mapped[float] = mapped_column(DECIMAL(10, 2))
    image_path: Mapped[str] = mapped_column(String(255), nullable=True)

# ---------------- LOGIN MANAGER ----------------
login_manager = LoginManager(app)
login_manager.login_view = "login"

@login_manager.user_loader
def load_user(user_id):
    with Session(engine) as session:
        return session.get(User, int(user_id))

# ---------------- UTILITIES ----------------
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def ensure_admin_user():
    # ถ้ายังไม่มี user เลย ให้สร้าง admin/123456 (role=admin)
    with Session(engine) as session:
        has_user = session.scalar(select(User).limit(1))
        if not has_user:
            admin = User(username="admin", role="admin")
            admin.set_password("123456")
            session.add(admin)
            session.commit()
            print("สร้างผู้ใช้ admin (123456) แล้ว")

def require_admin():
    if not current_user.is_authenticated or current_user.role != "admin":
        flash("คุณไม่มีสิทธิ์ทำรายการนี้", "warning")
        return False
    return True

# ---------------- ROUTES ----------------
@app.route("/")
@login_required
def home():
    return redirect(url_for("products"))

# --- Auth ---
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        with Session(engine) as session:
            user = session.scalar(select(User).where(User.username == username))
            if user and user.check_password(password):
                login_user(user)
                return redirect(url_for("products"))
            flash("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/register", methods=["GET", "POST"])
def register():
    # สมัครได้เฉพาะ user ปกติ (role=user) ; admin มีอยู่แล้ว
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        if not username or not password:
            flash("กรุณากรอกข้อมูลให้ครบ", "warning")
            return render_template("register.html")

        with Session(engine) as session:
            exists = session.scalar(select(User).where(User.username == username))
            if exists:
                flash("มีผู้ใช้นี้แล้ว", "warning")
                return render_template("register.html")
            u = User(username=username, role="user")
            u.set_password(password)
            session.add(u)
            session.commit()
    return render_template("register.html")

@app.route("/product/edit/<int:pid>", methods=["GET", "POST"])
@login_required
def edit_product(pid):
    if not require_admin():
        return redirect(url_for("products"))

    with Session(engine) as session:
        product = session.get(Product, pid)
        if not product:
            flash("ไม่พบข้อมูลสินค้า", "danger")
            return redirect(url_for("products"))

        if request.method == "POST":
            product.name = request.form["name"]
            product.category = request.form["category"]
            product.quantity = int(request.form["quantity"])
            product.price = float(request.form["price"])
            session.commit()
            flash("แก้ไขข้อมูลสินค้าสำเร็จ", "success")
            return redirect(url_for("products"))

    return render_template("edit_product.html", product=product)


# --- Products ---
@app.route("/products")
@login_required
def products():
    with Session(engine) as session:
        items = session.scalars(select(Product).order_by(Product.id.desc())).all()
    return render_template("products.html", items=items, is_admin=(current_user.role == "admin"))

@app.route("/product/add", methods=["GET", "POST"])
@login_required
def add_product():
    if not require_admin():
        return redirect(url_for("products"))

    shirt_types = ["คอปก", "แขนสั้น", "แขนยาว", "โปโล", "เชิ้ต", "ยืด"]

    if request.method == "POST":
        name = request.form["name"]
        category = request.form["category"]
        quantity = int(request.form["quantity"])
        price = float(request.form["price"])
        image_file = request.files.get("image")

        image_path = None
        if image_file and allowed_file(image_file.filename):
            filename = f"{int(time.time())}_{image_file.filename}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
            image_file.save(save_path)
            image_path = f"uploads/{filename}"

        with Session(engine) as session:
            p = Product(name=name, category=category, quantity=quantity, price=price, image_path=image_path)
            session.add(p)
            session.commit()
            flash("เพิ่มสินค้าเรียบร้อย", "success")
            return redirect(url_for("products"))

    return render_template("add_product.html", shirt_types=shirt_types)

@app.route("/product/delete/<int:pid>", methods=["POST"])
@login_required
def delete_product(pid):
    if not require_admin():
        return redirect(url_for("products"))

    with Session(engine) as session:
        p = session.get(Product, pid)
        if p:
            if p.image_path:
                try:
                    os.remove(os.path.join("static", p.image_path))
                except FileNotFoundError:
                    pass
            session.delete(p)
            session.commit()
            flash("ลบสินค้าแล้ว", "success")
    return redirect(url_for("products"))

# ---------------- MAIN ----------------
if __name__ == "__main__":
    Base.metadata.create_all(engine)
    ensure_admin_user()
    app.run(debug=True)
