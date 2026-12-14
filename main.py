import sqlite3
import logging
import dns.resolver
from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("server.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

app = FastAPI(title="QA Manual Testing Stand")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            login TEXT NOT NULL,
            password TEXT NOT NULL,
            gender TEXT NOT NULL,
            email TEXT NOT NULL,
            birth_date TEXT NOT NULL,
            role TEXT DEFAULT 'user'
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL
        )
    """)

    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        cursor.executemany(
            "INSERT INTO products (name, price, stock) VALUES (?, ?, ?)",
            [
                ("Механическая клавиатура", 4500, 3),
                ("Беспроводная мышь", 2200, 5),
                ("Коврик для мыши XL", 900, 10)
            ]
        )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            delivery_type TEXT NOT NULL,
            promo_code TEXT,
            total_price REAL NOT NULL,
            status TEXT DEFAULT 'Created'
        )
    """)

    conn.commit()
    conn.close()
    logging.info("База данных инициализирована успешно")


init_db()


def check_mx_record(email: str) -> bool:
    try:
        if "@" not in email:
            return False
        domain = email.split("@")[1]
        resolver = dns.resolver.Resolver()
        resolver.timeout = 3.0
        resolver.lifetime = 3.0
        records = resolver.resolve(domain, "MX")
        return len(records) > 0
    except Exception as e:
        logging.warning(f"Ошибка проверки MX для {email}: {e}")
        return False

class UserRegister(BaseModel):
    login: str
    password: str
    gender: str
    email: str
    birth_date: str


class UserLogin(BaseModel):
    email: str
    password: str


class CartItemAdd(BaseModel):
    user_id: int
    product_id: int
    quantity: int


class OrderCreate(BaseModel):
    user_id: int
    delivery_type: str
    promo_code: Optional[str] = ""


class OrderStatusUpdate(BaseModel):
    status: str


@app.get("/")
def serve_register():
    return FileResponse("index.html")


@app.get("/login")
def serve_login():
    return FileResponse("login.html")


@app.get("/cart")
def serve_cart():
    return FileResponse("cart.html")


@app.get("/orders")
def serve_orders():
    return FileResponse("orders.html")


@app.post("/api/register", status_code=201)
def register_user(user: UserRegister):
    logging.info(f"Попытка регистрации: login={user.login}, email={user.email}")
    if not check_mx_record(user.email):
        raise HTTPException(
            status_code=400,
            detail="Почтовый домен не существует или не принимает почту (нет MX-записи)"
        )

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM users WHERE email = ?", (user.email,))
    if cursor.fetchone():
        conn.close()
        logging.warning(f"Регистрация отклонена: дубликат email {user.email}")
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже зарегистрирован")

    role = "admin" if user.login.lower() == "admin" else "user"
    cursor.execute(
        "INSERT INTO users (login, password, gender, email, birth_date, role) VALUES (?, ?, ?, ?, ?, ?)",
        (user.login, user.password, user.gender, user.email, user.birth_date, role)
    )
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()

    logging.info(f"Пользователь зарегистрирован: id={user_id}, login={user.login}, role={role}")
    return {"id": user_id, "login": user.login, "role": role, "message": "Пользователь успешно зарегистрирован!"}


@app.post("/api/login")
def login_user(data: UserLogin):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, login, password, role FROM users WHERE email = ?",
        (data.email,)
    )
    row = cursor.fetchone()
    conn.close()

    if not row or row[2] != data.password:
        logging.warning(f"Неудачный вход для email={data.email}, введенный пароль={data.password}")
        raise HTTPException(status_code=401, detail="Неверный email или пароль")

    logging.info(f"Успешный вход: user_id={row[0]}, login={row[1]}, role={row[3]}")
    return {
        "id": row[0],
        "login": row[1],
        "role": row[3],
        "message": "Вход выполнен успешно!"
    }


@app.get("/api/products")
def get_products():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price, stock FROM products")
    rows = cursor.fetchall()
    conn.close()
    return [{"id": r[0], "name": r[1], "price": r[2], "stock": r[3]} for r in rows]


@app.post("/api/cart", status_code=201)
def add_to_cart(item: CartItemAdd):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute("SELECT name, price, stock FROM products WHERE id = ?", (item.product_id,))
    product = cursor.fetchone()
    if not product:
        conn.close()
        raise HTTPException(status_code=404, detail="Товар не найден")

    name, price, stock = product
    if item.quantity > stock:
        conn.close()
        logging.warning(
            f"Недостаточно товара на складе: product_id={item.product_id}, запрошено={item.quantity}, остаток={stock}")
        raise HTTPException(status_code=400, detail=f"Недостаточно товара на складе (доступно: {stock} шт.)")

    cursor.execute(
        "INSERT INTO cart_items (user_id, product_id, product_name, price, quantity) VALUES (?, ?, ?, ?, ?)",
        (item.user_id, item.product_id, name, price, item.quantity)
    )
    conn.commit()
    item_id = cursor.lastrowid
    conn.close()
    logging.info(f"Товар добавлен в корзину: user_id={item.user_id}, product={name}, qty={item.quantity}")
    return {"id": item_id, "message": "Товар добавлен в корзину"}


@app.get("/api/cart/{user_id}")
def get_user_cart(user_id: int):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, product_id, product_name, price, quantity FROM cart_items WHERE user_id = ?",
        (user_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [
        {"id": r[0], "product_id": r[1], "product_name": r[2], "price": r[3], "quantity": r[4]}
        for r in rows
    ]


@app.delete("/api/cart/{item_id}")
def delete_cart_item(item_id: int):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cart_items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return {"message": "Позиция удалена"}


@app.post("/api/orders", status_code=201)
def create_order(order: OrderCreate):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute("SELECT product_id, product_name, price, quantity FROM cart_items WHERE user_id = ?",
                   (order.user_id,))
    cart_rows = cursor.fetchall()
    if not cart_rows:
        conn.close()
        raise HTTPException(status_code=400, detail="Корзина пуста")

    items_total = sum(r[2] * r[3] for r in cart_rows)
    delivery_cost = 500 if order.delivery_type == "courier" else 0
    promo = (order.promo_code or "").strip().upper()

    if promo == "SALE10":
        items_total = items_total * 0.9
    elif promo == "FREE":
        delivery_cost = 0
    elif promo == "EXPIRED":
        conn.close()
        logging.warning(f"Попытка применить просроченный промокод пользователем {order.user_id}")
        raise HTTPException(status_code=400, detail="Срок действия промокода истек")
    elif promo != "":
        conn.close()
        raise HTTPException(status_code=400, detail="Неверный промокод")

    final_total = items_total + delivery_cost

    for r in cart_rows:
        prod_id, _, _, qty = r
        cursor.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (qty, prod_id))

    cursor.execute(
        "INSERT INTO orders (user_id, delivery_type, promo_code, total_price, status) VALUES (?, ?, ?, ?, ?)",
        (order.user_id, order.delivery_type, promo, final_total, "Created")
    )
    order_id = cursor.lastrowid

    cursor.execute("DELETE FROM cart_items WHERE user_id = ?", (order.user_id,))
    conn.commit()
    conn.close()

    logging.info(f"Создан заказ #{order_id} для user_id={order.user_id}, сумма={final_total}")
    return {"order_id": order_id, "total_price": final_total, "message": "Заказ успешно оформлен!"}


@app.get("/api/orders")
def get_all_orders(user_id: Optional[int] = None):
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    if user_id:
        cursor.execute(
            "SELECT id, user_id, delivery_type, promo_code, total_price, status FROM orders WHERE user_id = ?",
            (user_id,))
    else:
        cursor.execute("SELECT id, user_id, delivery_type, promo_code, total_price, status FROM orders")
    rows = cursor.fetchall()
    conn.close()
    return [
        {"id": r[0], "user_id": r[1], "delivery_type": r[2], "promo_code": r[3], "total_price": r[4], "status": r[5]}
        for r in rows
    ]


@app.patch("/api/orders/{order_id}/status")
def update_order_status(order_id: int, data: OrderStatusUpdate, x_user_role: Optional[str] = Header(None)):
    if x_user_role != "admin":
        logging.error(f"Попытка несанкционированной смены статуса заказа #{order_id} с ролью {x_user_role}")
        raise HTTPException(status_code=403, detail="Доступ запрещен: требуются права администратора")

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE orders SET status = ? WHERE id = ?", (data.status, order_id))
    conn.commit()
    conn.close()
    logging.info(f"Статус заказа #{order_id} изменен на {data.status}")
    return {"message": f"Статус заказа #{order_id} обновлен на {data.status}"}


