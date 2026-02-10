
```python
import logging
import sqlite3
import asyncio
import secrets
import string
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# ================= КОНФИГ (ЗАПОЛНИ СВОЕ) =================
TOKEN = "8511540675:AAFjw5YgybgboGKEZ_3xgfUcU42qGSB7hM8" 
ADMIN_ID = 5000488732
DEFAULT_PASSWORD_LENGTH = 8  # Длина пароля по умолчанию
# =========================================================

# Подключение к базе данных
db = sqlite3.connect("products.db")
sql = db.cursor()

def init_db():
    sql.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT,
        name TEXT,
        price_1_day INTEGER, price_3_days INTEGER, price_7_days INTEGER, price_30_days INTEGER
    )""")
    sql.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 0)")
    sql.execute("CREATE TABLE IF NOT EXISTS admin_users (user_id INTEGER PRIMARY KEY)")
    sql.execute("INSERT OR IGNORE INTO admin_users (user_id) VALUES (?)", (ADMIN_ID,))
    
    sql.execute("""CREATE TABLE IF NOT EXISTS keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        duration_days INTEGER,
        key_value TEXT UNIQUE,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )""")
    
    sql.execute("""CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_name TEXT,
        key_value TEXT,
        duration_days INTEGER,
        buy_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    
    # Новая таблица для паролей
    sql.execute("""CREATE TABLE IF NOT EXISTS user_passwords (
        user_id INTEGER PRIMARY KEY,
        password TEXT UNIQUE,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )""")

    db.commit()

def generate_password(length=DEFAULT_PASSWORD_LENGTH):
    """Генерация случайного пароля"""
    alphabet = string.ascii_letters + string.digits  # Буквы и цифры
    password = ''.join(secrets.choice(alphabet) for _ in range(length))
    return password

def get_or_create_password(user_id):
    """Получить существующий пароль или создать новый"""
    sql.execute("SELECT password FROM user_passwords WHERE user_id = ?", (user_id,))
    result = sql.fetchone()
    
    if result:
        return result[0]
    else:
        # Создаем пользователя если его нет
        sql.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        
        # Генерируем новый уникальный пароль
        while True:
            new_password = generate_password()
            sql.execute("SELECT 1 FROM user_passwords WHERE password = ?", (new_password,))
            if not sql.fetchone():
                break
        
        sql.execute("INSERT INTO user_passwords (user_id, password) VALUES (?, ?)", (user_id, new_password))
        db.commit()
        return new_password

init_db()

bot = Bot(token=TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# --- Состояния ---
class AddProduct(StatesGroup):
    category = State()
    name = State()
    p1 = State(); p3 = State(); p7 = State(); p30 = State()

class AddKey(StatesGroup):
    product_id = State(); duration_days = State(); key_value = State()

class UserPanelStates(StatesGroup):
    manage_balance_id = State(); manage_balance_amount = State()

class AdminStates(StatesGroup):
    add_admin = State()

class PasswordStates(StatesGroup):
    waiting_for_password = State()
    reset_password_for_user = State()

# --- Вспомогательные функции ---
def is_admin(user_id):
    sql.execute("SELECT 1 FROM admin_users WHERE user_id = ?", (user_id,))
    return sql.fetchone() is not None

def check_password(user_id, password):
    """Проверка пароля пользователя"""
    sql.execute("SELECT password FROM user_passwords WHERE user_id = ?", (user_id,))
    result = sql.fetchone()
    return result and result[0] == password

def main_menu_kb():
    return types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🛒 Каталог", callback_data="catalog")],
        [types.InlineKeyboardButton(text="👤 Профиль", callback_data="profile"), 
         types.InlineKeyboardButton(text="🔑 Мои заказы", callback_data="my_orders")],
        [types.InlineKeyboardButton(text="💰 Баланс", callback_data="balance")],
        [types.InlineKeyboardButton(text="🔐 Мой пароль", callback_data="my_password")]
    ])

async def return_to_admin_panel(entity):
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="➕ Добавить товар", callback_data="add_product_start")],
        [types.InlineKeyboardButton(text="🔑 Добавить ключи", callback_data="add_keys_start")],
        [types.InlineKeyboardButton(text="🗑️ Удалить товар", callback_data="delete_products_list")],
        [types.InlineKeyboardButton(text="👥 Упр. пользователями", callback_data="manage_users_menu")],
        [types.InlineKeyboardButton(text="🔐 Упр. паролями", callback_data="manage_passwords_menu")],
        [types.InlineKeyboardButton(text="⬅️ В меню", callback_data="menu")]
    ])
    if isinstance(entity, types.CallbackQuery): 
        await entity.message.edit_text("⚙️ Админка", reply_markup=kb)
    else: 
        await entity.answer("⚙️ Админка", reply_markup=kb)

# --- Обработчики паролей ---

@dp.callback_query(F.data == "my_password")
async def show_my_password(call: types.CallbackQuery):
    """Показать пароль пользователя"""
    password = get_or_create_password(call.from_user.id)
    await call.message.edit_text(
        f"🔐 <b>Ваш уникальный пароль</b>\n\n"
        f"Пароль: <code>{password}</code>\n\n"
        f"Используйте этот пароль для доступа к функциям бота.\n"
        f"Сохраните его в надежном месте!",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="🔄 Сгенерировать новый", callback_data="regenerate_password")],
            [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
        ]),
        parse_mode="HTML"
    )

@dp.callback_query(F.data == "regenerate_password")
async def regenerate_password(call: types.CallbackQuery):
    """Сгенерировать новый пароль для пользователя"""
    # Генерируем новый уникальный пароль
    while True:
        new_password = generate_password()
        sql.execute("SELECT 1 FROM user_passwords WHERE password = ? AND user_id != ?", 
                   (new_password, call.from_user.id))
        if not sql.fetchone():
            break
    
    sql.execute("UPDATE user_passwords SET password = ? WHERE user_id = ?", 
               (new_password, call.from_user.id))
    db.commit()
    
    await call.message.edit_text(
        f"✅ <b>Новый пароль сгенерирован!</b>\n\n"
        f"Ваш новый пароль: <code>{new_password}</code>\n\n"
        f"⚠️ Старый пароль больше не действителен!",
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
        ]),
        parse_mode="HTML"
    )
    await call.answer("Пароль обновлен!")

# --- Меню управления паролями для админа ---
@dp.callback_query(F.data == "manage_passwords_menu")
async def manage_passwords_menu(call: types.CallbackQuery):
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="🔍 Посмотреть пароль пользователя", callback_data="view_user_password")],
        [types.InlineKeyboardButton(text="🔄 Сбросить пароль пользователя", callback_data="reset_user_password_start")],
        [types.InlineKeyboardButton(text="📋 Список всех паролей", callback_data="list_all_passwords")],
        [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="admin")]
    ])
    await call.message.edit_text("🔐 Управление паролями", reply_markup=kb)

@dp.callback_query(F.data == "view_user_password")
async def view_user_password_start(call: types.CallbackQuery, state: FSMContext):
    """Начать процесс просмотра пароля пользователя"""
    await call.message.answer("Введите ID пользователя для просмотра пароля:")
    await state.set_state(PasswordStates.waiting_for_password)

@dp.message(PasswordStates.waiting_for_password)
async def view_user_password_handler(message: types.Message, state: FSMContext):
    """Показать пароль пользователя"""
    try:
        user_id = int(message.text)
        sql.execute("SELECT password FROM user_passwords WHERE user_id = ?", (user_id,))
        result = sql.fetchone()
        
        if result:
            password = result[0]
            await message.answer(
                f"🔐 <b>Пароль пользователя {user_id}</b>\n\n"
                f"Пароль: <code>{password}</code>",
                parse_mode="HTML"
            )
        else:
            # Создаем пароль если его нет
            password = get_or_create_password(user_id)
            await message.answer(
                f"✅ <b>Создан новый пароль для пользователя {user_id}</b>\n\n"
                f"Пароль: <code>{password}</code>",
                parse_mode="HTML"
            )
    except ValueError:
        await message.answer("❌ ID пользователя должен быть числом.")
    except Exception as e:
        logging.error(f"Ошибка при получении пароля: {e}")
        await message.answer("Произошла ошибка при получении пароля.")
    finally:
        await state.clear()
        await return_to_admin_panel(message)

@dp.callback_query(F.data == "reset_user_password_start")
async def reset_user_password_start(call: types.CallbackQuery, state: FSMContext):
    """Начать процесс сброса пароля пользователя"""
    await call.message.answer("Введите ID пользователя для сброса пароля:")
    await state.set_state(PasswordStates.reset_password_for_user)

@dp.message(PasswordStates.reset_password_for_user)
async def reset_user_password_handler(message: types.Message, state: FSMContext):
    """Сбросить пароль пользователя"""
    try:
        user_id = int(message.text)
        
        # Генерируем новый уникальный пароль
        while True:
            new_password = generate_password()
            sql.execute("SELECT 1 FROM user_passwords WHERE password = ? AND user_id != ?", 
                       (new_password, user_id))
            if not sql.fetchone():
                break
        
        # Обновляем или создаем пароль
        sql.execute("INSERT OR REPLACE INTO user_passwords (user_id, password) VALUES (?, ?)", 
                   (user_id, new_password))
        sql.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
        db.commit()
        
        await message.answer(
            f"✅ <b>Пароль пользователя {user_id} сброшен!</b>\n\n"
            f"Новый пароль: <code>{new_password}</code>\n\n"
            f"Сообщите пользователю новый пароль.",
            parse_mode="HTML"
        )
        
        # Отправляем уведомление пользователю (если он есть в боте)
        try:
            await bot.send_message(
                user_id,
                f"🔐 <b>Ваш пароль был сброшен администратором!</b>\n\n"
                f"Ваш новый пароль: <code>{new_password}</code>\n\n"
                f"Используйте его для доступа к функциям бота.",
                parse_mode="HTML"
            )
        except:
            pass  # Пользователь не начинал диалог с ботом
        
    except ValueError:
        await message.answer("❌ ID пользователя должен быть числом.")
    except Exception as e:
        logging.error(f"Ошибка при сбросе пароля: {e}")
        await message.answer("Произошла ошибка при сбросе пароля.")
    finally:
        await state.clear()
        await return_to_admin_panel(message)

@dp.callback_query(F.data == "list_all_passwords")
async def list_all_passwords(call: types.CallbackQuery):
    """Показать все пароли"""
    sql.execute("SELECT u.user_id, up.password FROM users u LEFT JOIN user_passwords up ON u.user_id = up.user_id ORDER BY u.user_id")
    users = sql.fetchall()
    
    if not users:
        await call.message.edit_text("В базе нет пользователей.")
        return
    
    text = "<b>📋 Список всех пользователей и паролей:</b>\n\n"
    for user_id, password in users:
        password_display = f"<code>{password}</code>" if password else "❌ Нет пароля"
        text += f"👤 <code>{user_id}</code> — {password_display}\n"
    
    await call.message.edit_text(
        text,
        reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_passwords_menu")]
        ]),
        parse_mode="HTML"
    )

# --- Обновленный стартовый обработчик ---
@dp.message(Command("start"))
async def start(message: types.Message):
    """Обработчик команды /start"""
    # Создаем или получаем пароль для пользователя
    password = get_or_create_password(message.from_user.id)
    
    welcome_text = (
        "👋 <b>Добро пожаловать!</b>\n\n"
        f"Ваш уникальный пароль: <code>{password}</code>\n\n"
        "Сохраните этот пароль в надежном месте! "
        "Он потребуется для доступа к некоторым функциям бота.\n\n"
        "Используйте меню ниже для навигации:"
    )
    
    await message.answer(welcome_text, reply_markup=main_menu_kb(), parse_mode="HTML")

# --- Обновленный обработчик профиля ---
@dp.callback_query(F.data == "profile")
async def profile(call: types.CallbackQuery):
    sql.execute("SELECT balance FROM users WHERE user_id=?", (call.from_user.id,))
    res = sql.fetchone()
    balance = res[0] if res else 0
    
    # Получаем пароль
    password = get_or_create_password(call.from_user.id)
    
    text = (
        f"<b>👤 Профиль</b>\n\n"
        f"🆔 Ваш ID: <code>{call.from_user.id}</code>\n"
        f"🔐 Ваш пароль: <code>{password}</code>\n"
        f"💰 Баланс: {balance}₽\n\n"
        f"<i>Пароль нужен для доступа к некоторым функциям бота</i>"
    )
    
    await call.message.edit_text(text, reply_markup=main_menu_kb(), parse_mode="HTML")

# --- Функция для запроса пароля ---
async def ask_for_password(message: types.Message, user_id: int, action: str):
    """Запросить пароль у пользователя"""
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="❌ Отмена", callback_data="menu")]
    ])
    
    await message.answer(
        f"🔐 Для {action} требуется ввести ваш пароль.\n"
        f"Пароль был выдан вам при первом использовании бота (/start).\n\n"
        f"Введите ваш пароль:",
        reply_markup=kb
    )

# --- Пример использования пароля в какой-либо функции ---
# Например, для пополнения баланса можно добавить проверку пароля:

class PaymentStates(StatesGroup):
    enter_password = State()
    enter_amount = State()

@dp.callback_query(F.data == "deposit_balance")
async def deposit_balance_start(call: types.CallbackQuery, state: FSMContext):
    """Начать процесс пополнения баланса с проверкой пароля"""
    await call.message.answer("🔐 Для пополнения баланса введите ваш пароль:")
    await state.set_state(PaymentStates.enter_password)

@dp.message(PaymentStates.enter_password)
async def check_password_for_deposit(message: types.Message, state: FSMContext):
    """Проверить пароль и запросить сумму"""
    if check_password(message.from_user.id, message.text):
        await state.update_data(password_verified=True)
        await message.answer("✅ Пароль верный!\n\nВведите сумму для пополнения:")
        await state.set_state(PaymentStates.enter_amount)
    else:
        await message.answer("❌ Неверный пароль! Попробуйте еще раз или используйте /start чтобы узнать свой пароль.")
        # Можно добавить счетчик попыток

@dp.message(PaymentStates.enter_amount)
async def process_deposit(message: types.Message, state: FSMContext):
    """Обработать пополнение баланса"""
    try:
        amount = int(message.text)
        if amount <= 0:
            await message.answer("❌ Сумма должна быть положительной!")
            return
            
        sql.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", 
                   (amount, message.from_user.id))
        db.commit()
        
        await message.answer(f"✅ Баланс успешно пополнен на {amount}₽!")
        
    except ValueError:
        await message.answer("❌ Введите число!")
    except Exception as e:
        logging.error(f"Ошибка при пополнении: {e}")
        await message.answer("❌ Произошла ошибка!")
    finally:
        await state.clear()
        await message.answer("Главное меню:", reply_markup=main_menu_kb())

# --- Остальной код без изменений (как в предыдущей версии) ---

@dp.callback_query(F.data == "admin")
async def admin_panel_callback(call: types.CallbackQuery):
    if is_admin(call.from_user.id): 
        await return_to_admin_panel(call)
    else: 
        await call.answer("У вас нет доступа к админ-панели.", show_alert=True)

@dp.callback_query(F.data == "my_orders")
async def my_orders(call: types.CallbackQuery):
    sql.execute("SELECT id, product_name, key_value, duration_days, buy_date FROM purchases WHERE user_id=? ORDER BY id DESC LIMIT 10", (call.from_user.id,))
    rows = sql.fetchall()
    
    if not rows:
        return await call.message.edit_text("У вас пока нет покупок.", reply_markup=main_menu_kb())

    text = "<b>📂 Ваши последние заказы:</b>\n\n"
    builder = InlineKeyboardBuilder()
    
    for r in rows:
        text += f"📦 {r[1]} ({r[3]} дн.)\n🔑 <code>{r[2]}</code>\n📅 {r[4]}\n\n"
        builder.row(types.InlineKeyboardButton(text=f"🗑️ Удалить заказ №{r[0]} из истории", callback_data=f"delete_order_{r[0]}"))
    
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="menu"))
    await call.message.edit_text(text, reply_markup=builder.as_markup(), parse_mode="HTML")

@dp.callback_query(F.data.startswith("delete_order_"))
async def delete_order(call: types.CallbackQuery):
    order_id = int(call.data.split("_")[2])
    sql.execute("DELETE FROM purchases WHERE id=? AND user_id=?", (order_id, call.from_user.id))
    db.commit()
    await call.answer("Заказ удален из истории.")
    await my_orders(call)

@dp.callback_query(F.data == "catalog")
async def catalog(call: types.CallbackQuery):
    kb = types.InlineKeyboardMarkup(inline_keyboard=[
        [types.InlineKeyboardButton(text="Android", callback_data="category_android")],
        [types.InlineKeyboardButton(text="iOS", callback_data="category_ios")],
        [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="menu")]
    ])
    await call.message.edit_text("Выберите категорию:", reply_markup=kb)

@dp.callback_query(F.data.startswith("category_"))
async def show_products(call: types.CallbackQuery):
    category = call.data.split("_")[1]
    sql.execute("SELECT id, name FROM products WHERE LOWER(category)=?", (category,))
    products = sql.fetchall()
    if not products:
        return await call.message.edit_text("Пусто.", reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[types.InlineKeyboardButton(text="⬅️ Назад", callback_data="catalog")]]))
    
    kb = [[types.InlineKeyboardButton(text=f"{p[1]}", callback_data=f"item_{p[0]}")] for p in products]
    kb.append([types.InlineKeyboardButton(text="⬅️ Назад", callback_data="catalog")])
    await call.message.edit_text("Выберите товар:", reply_markup=types.InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("item_"))
async def item_details(call: types.CallbackQuery):
    pid = int(call.data.split("_")[1])
    sql.execute("SELECT * FROM products WHERE id=?", (pid,))
    item = sql.fetchone()

    builder = In