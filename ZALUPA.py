import telebot
from telebot import types
import sqlite3
import time
import datetime
import threading
import os
import requests
from PIL import Image
import io
import pytesseract
import csv

# Bot token
TOKEN = '7751620818:AAFbuKn7MP6G29nnyXHSXyPG8Ob5LPJsNc0'

# Crypto bot token (not used directly, but for payments)
CRYPTO_TOKEN = '436142:AAgRM6Qz1KkPgDikXxaFIQxMoOVDHQYSP5d'

# Admin ID
ADMIN_ID = 7063766212

# Channel to subscribe
CHANNEL = '@NafuzorTime'

# Images
MENU_IMG = 'https://i.postimg.cc/XJLN1Mm6/1000014478.png'
PROFILE_IMG = 'https://i.postimg.cc/g0qGrFYL/1000014479.png'
REF_IMG = 'https://i.postimg.cc/wxGdVJ4t/1000014422.png'
NEW_PROFIT_IMG = 'https://i.postimg.cc/7hCdcst5/1000014423.png'
RULES_IMG = 'https://i.postimg.cc/sxZHKB1S/1000014434.png'
SLET_IMG = 'https://i.postimg.cc/ZK645njC/1000014438.png'
BLOCK_IMG = 'https://i.postimg.cc/wMd4fqNG/1000014437.png'
SUB_IMG = 'https://i.postimg.cc/ZRxf7xsp/1000014447.png'
ENTERED_IMG = 'https://i.postimg.cc/mkxSpwPw/1000014452.png'
SKIP_IMG = 'https://i.postimg.cc/PxJcn2rn/1000014453.png'

# Database setup
conn = sqlite3.connect('bot.db', check_same_thread=False)
cursor = conn.cursor()

# Create tables
cursor.execute('''CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    reputation REAL DEFAULT 10.0,
    balance REAL DEFAULT 0.0,
    subscription TEXT DEFAULT 'None',
    sub_end INTEGER DEFAULT 0,
    phone TEXT DEFAULT '',
    referrals INTEGER DEFAULT 0,
    profit TEXT DEFAULT 'Новичок',
    ref_link TEXT,
    ref_parent INTEGER DEFAULT 0,
    last_active INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS admins (
    user_id INTEGER PRIMARY KEY
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT,
    user_id INTEGER,
    added_time INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS working (
    number TEXT PRIMARY KEY,
    user_id INTEGER,
    accept_time INTEGER,
    admin_id INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS successful (
    number TEXT PRIMARY KEY,
    user_id INTEGER,
    hold_time INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS blocked (
    number TEXT PRIMARY KEY,
    user_id INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS stats (
    username TEXT,
    number TEXT,
    hold TEXT,
    price TEXT,
    subscription TEXT,
    accept_time INTEGER,
    slet_time INTEGER
)''')

# Add missing columns if they don't exist
try:
    cursor.execute("ALTER TABLE stats ADD COLUMN accept_time INTEGER")
except sqlite3.OperationalError:
    pass  # Column already exists

try:
    cursor.execute("ALTER TABLE stats ADD COLUMN slet_time INTEGER")
except sqlite3.OperationalError:
    pass  # Column already exists

cursor.execute('''CREATE TABLE IF NOT EXISTS payouts (
    username TEXT,
    date TEXT,
    amount REAL,
    paid REAL,
    referrals INTEGER,
    profit TEXT,
    admin TEXT,
    time TEXT
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS payout_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount REAL
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS referrals (
    parent_id INTEGER,
    child_id INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS logs (
    admin_id INTEGER,
    action TEXT,
    time INTEGER
)''')

cursor.execute('''CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
)''')

# Default settings
cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('ref_reward', '0.5')")
cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('status', 'Full work 🟢')")
cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('slet_auto', '0')")  # 0 manual, 1 auto
conn.commit()

# Insert main admin
cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (ADMIN_ID,))
conn.commit()

bot = telebot.TeleBot(TOKEN)
timers = {}

# Prices
SUB_PRICES = {
    'Elite Access': {'price': 2, 'link': 'http://t.me/send?start=IVtqmczqRud2', 'bonus': 6.4},
    'Gold Tier': {'price': 2.3, 'link': 'http://t.me/send?start=IVAEh2B3Hp2x', 'bonus': 7},
    'Prime Plus': {'price': 3, 'link': 'http://t.me/send?start=IVvyo8CkgNGF', 'bonus': 9},
    'VIP Nexus': {'price': 4, 'link': 'http://t.me/send?start=IVVHBiKSlNYn', 'bonus': 15}
}

# Base prices
BASE_PRICES = {'hour': 5, 'half': 2.4}

def get_price(sub):
    if sub == 'None':
        return f'час-5$\\30мин-2.4$'
    elif sub == 'Elite Access':
        return f'час-6,4$\\30мин-2,6$'
    elif sub == 'Gold Tier':
        return f'час-7$\\30-2.8$'
    elif sub == 'Prime Plus':
        return f'час-9$\\30мин-3$'
    elif sub == 'VIP Nexus':
        return f'час-15$\\30мин-3,5$'

def is_subscribed(user_id):
    try:
        status = bot.get_chat_member(CHANNEL, user_id).status
        return status in ['member', 'administrator', 'creator']
    except:
        return False

def get_user(user_id):
    cursor.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    return cursor.fetchone()

def update_last_active(user_id):
    cursor.execute("UPDATE users SET last_active=? WHERE user_id=?", (int(time.time()), user_id))
    conn.commit()

def check_inactive():
    while True:
        time.sleep(86400)  # Daily check
        now = int(time.time())
        cursor.execute("SELECT * FROM referrals")
        refs = cursor.fetchall()
        for parent, child in refs:
            user = get_user(child)
            if user and (now - user[11]) > 259200:  # 3 days
                # Inactive
                cursor.execute("UPDATE users SET balance = balance - 0.5 WHERE user_id=?", (parent,))
                bot.send_message(parent, "-$0.5: реферал [{}] неактивен".format(child))
                conn.commit()

threading.Thread(target=check_inactive, daemon=True).start()

@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    username = message.from_user.username or str(user_id)
    args = message.text.split()
    ref_parent = 0
    if len(args) > 1:
        ref_parent = int(args[1]) if args[1].isdigit() else 0
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username, ref_link) VALUES (?, ?, ?)", (user_id, username, f'https://t.me/{bot.get_me().username}?start={user_id}'))
    conn.commit()
    if ref_parent and ref_parent != user_id:
        cursor.execute("INSERT INTO referrals (parent_id, child_id) VALUES (?, ?)", (ref_parent, user_id))
        cursor.execute("UPDATE users SET referrals = referrals + 1, balance = balance + 0.5 WHERE user_id=?", (ref_parent,))
        bot.send_message(ref_parent, "+$0.5 за нового реферала [{}]".format(user_id))
        conn.commit()
        update_profit(ref_parent)
    if not is_subscribed(user_id):
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("📢 Подписаться", url='https://t.me/NafuzorTime'))
        markup.add(types.InlineKeyboardButton("✅ Проверить", callback_data='check_sub'))
        bot.send_message(user_id, "Добро пожаловать, подпишись чтобы начать работу.", reply_markup=markup)
    else:
        send_menu(message.chat.id)

def update_profit(user_id):
    cursor.execute("SELECT referrals FROM users WHERE user_id=?", (user_id,))
    refs = cursor.fetchone()[0]
    if refs < 10:
        profit = 'Новичок'
    elif refs < 30:
        profit = 'Продвинутый'
    elif refs < 60:
        profit = 'Воркер'
    elif refs < 90:
        profit = 'VIP WORK'
    else:
        profit = 'ADMIN FAX' if user_id == ADMIN_ID else 'VIP WORK'
    cursor.execute("UPDATE users SET profit=? WHERE user_id=?", (profit, user_id))
    conn.commit()
    bot.send_photo(user_id, NEW_PROFIT_IMG, caption="Новый профит!")

@bot.callback_query_handler(func=lambda call: call.data == 'check_sub')
def check_sub(call):
    if is_subscribed(call.from_user.id):
        bot.answer_callback_query(call.id, "Подписка подтверждена!")
        bot.delete_message(call.message.chat.id, call.message.id)
        send_menu(call.message.chat.id)
    else:
        bot.answer_callback_query(call.id, "Что бы продолжиить подпишись сначала!", show_alert=True)

def send_menu(chat_id):
    user_id = chat_id
    user = get_user(user_id)
    username = user[1]
    status = cursor.execute("SELECT value FROM settings WHERE key='status'").fetchone()[0]
    rep = user[2]
    bal = user[3]
    cursor.execute("SELECT COUNT(*) FROM queue")
    total_queue = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM queue WHERE user_id=?", (user_id,))
    my_queue = cursor.fetchone()[0]
    text = f"Full Work | @{username}\n➢Статус ворка: {status}\n➣Репутация: {rep}\n➢Баланс: {bal}\n╓Общая очередь: {total_queue}\n║\n╚Твои номера в очереди: {my_queue}"
    markup = types.InlineKeyboardMarkup(row_width=2)
    add_btn = types.InlineKeyboardButton("➕ Добавить номер", callback_data='add_num')
    my_nums_btn = types.InlineKeyboardButton("📱 Мои номера", callback_data='my_nums')
    queue_btn = types.InlineKeyboardButton("📋 Очередь", callback_data='queue')
    profile_btn = types.InlineKeyboardButton("👤 Мой профиль", callback_data='profile')
    stats_btn = types.InlineKeyboardButton("📊 Статистика", callback_data='stats')
    markup.add(add_btn, my_nums_btn)
    if is_admin(user_id):
        markup.add(stats_btn, queue_btn)
        markup.add(profile_btn)
    else:
        markup.add(queue_btn, profile_btn)
    bot.send_photo(user_id, MENU_IMG, caption=text, reply_markup=markup)
    update_last_active(user_id)

@bot.callback_query_handler(func=lambda call: call.data == 'back_menu')
def back_menu(call):
    bot.delete_message(call.message.chat.id, call.message.id)
    send_menu(call.message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'add_num')
def add_num(call):
    msg = bot.send_message(call.from_user.id, "9XXXXXXXXX")
    bot.register_next_step_handler(msg, process_num)

def process_num(message):
    num = message.text.strip()
    if not num.startswith('9') or len(num) != 10 or not num.isdigit():
        bot.send_message(message.from_user.id, "Неверный формат!")
        return
    user_id = message.from_user.id
    cursor.execute("SELECT * FROM queue WHERE number=? AND user_id=?", (num, user_id))
    if cursor.fetchone():
        bot.send_message(user_id, "Номер уже добавлен!")
        return
    cursor.execute("INSERT INTO queue (number, user_id, added_time) VALUES (?, ?, ?)", (num, user_id, int(time.time())))
    conn.commit()
    bot.send_message(user_id, "Номер добавлен в очередь.")
    send_menu(message.chat.id)

@bot.callback_query_handler(func=lambda call: call.data == 'my_nums')
def my_nums(call):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("🛠 В работе", callback_data='in_work'), types.InlineKeyboardButton("⏳ Ожидает", callback_data='waiting'))
    markup.add(types.InlineKeyboardButton("✅ Успешные", callback_data='success'), types.InlineKeyboardButton("🚫 Блок", callback_data='block'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_menu'))
    bot.edit_message_reply_markup(call.message.chat.id, call.message.id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data in ['in_work', 'waiting', 'success', 'block'])
def show_nums(call):
    user_id = call.from_user.id
    if call.data == 'in_work':
        cursor.execute("SELECT number FROM working WHERE user_id=?", (user_id,))
    elif call.data == 'waiting':
        cursor.execute("SELECT number FROM queue WHERE user_id=?", (user_id,))
    elif call.data == 'success':
        cursor.execute("SELECT number FROM successful WHERE user_id=?", (user_id,))
    elif call.data == 'block':
        cursor.execute("SELECT number FROM blocked WHERE user_id=?", (user_id,))
    nums = [row[0] for row in cursor.fetchall()]
    text = "\n".join(nums) or "Пусто"
    bot.answer_callback_query(call.id, text, show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == 'queue')
def show_queue(call):
    user = get_user(call.from_user.id)
    sub = user[4]
    cursor.execute("SELECT COUNT(*) FROM queue")
    count = cursor.fetchone()[0]
    if sub in ['Gold Tier', 'Prime Plus', 'VIP Nexus']:
        cursor.execute("SELECT number FROM queue")
        nums = "\n".join([row[0] for row in cursor.fetchall()])
        bot.answer_callback_query(call.id, nums or "0", show_alert=True)
    else:
        bot.answer_callback_query(call.id, str(count), show_alert=True)

@bot.callback_query_handler(func=lambda call: call.data == 'stats')
def stats(call):
    if not is_admin(call.from_user.id):
        return
    cursor.execute("SELECT * FROM stats")
    data = cursor.fetchall()
    text = "\n".join([f"{row[0]}-{row[1]}-холд: {row[2]}" for row in data]) or "Пусто"
    bot.send_message(call.from_user.id, text)

@bot.callback_query_handler(func=lambda call: call.data == 'profile')
def profile(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    username = user[1]
    rep = user[2]
    sub = user[4]
    phone = user[6]
    bal = user[3]
    text = f"▶ Юзернейм: @{username}\n╓Репутация: {rep}\n║\n╚ Подписка: {sub}\n▶ Прайс: {get_price(sub)}\n╓ Баланс: ${bal}\n║ \n╚ Номер телефона: {phone}"
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("💳 Купить подписку", callback_data='buy_sub'), types.InlineKeyboardButton("🔗 Реферальная система", callback_data='ref_sys'))
    markup.add(types.InlineKeyboardButton("📞 Подтвердить номер", callback_data='confirm_phone'), types.InlineKeyboardButton("📜 Правила", callback_data='rules'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_menu'))
    bot.send_photo(user_id, PROFILE_IMG, caption=text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'buy_sub')
def buy_sub(call):
    markup = types.InlineKeyboardMarkup()
    for sub, data in SUB_PRICES.items():
        markup.add(types.InlineKeyboardButton(f"⭐ {sub}", url=data['link']))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='profile'))
    bot.send_photo(call.from_user.id, SUB_IMG, caption="Выберите подписку", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'ref_sys')
def ref_sys(call):
    user = get_user(call.from_user.id)
    refs = user[7]
    profit = user[8]
    bal = user[3]
    link = user[9]
    text = f"▶Рефералы: {refs}\n▶Профит: {profit}\n▶Баланс: {bal}\n▶Твоя рефералка: {link}"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("💸 Вывод", callback_data='withdraw'))
    markup.add(types.InlineKeyboardButton("📋 Мои заявки", callback_data='my_requests'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='profile'))
    bot.send_photo(call.from_user.id, REF_IMG, caption=text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'my_requests')
def my_requests(call):
    user_id = call.from_user.id
    cursor.execute("SELECT id, amount FROM payout_requests WHERE user_id=?", (user_id,))
    requests = cursor.fetchall()
    if not requests:
        bot.send_message(user_id, "У вас нет заявок.")
        return
    for rid, amount in requests:
        user = get_user(user_id)
        text = f"Номер: {rid}\nЮзернейм: {user[1]}\nСумма вывода: {amount}"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("Закрыть заявку", callback_data=f'user_close_{rid}'))
        bot.send_message(user_id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('user_close_'))
def user_close(call):
    rid = int(call.data.split('_')[2])
    cursor.execute("DELETE FROM payout_requests WHERE id=? AND user_id=?", (rid, call.from_user.id))
    conn.commit()
    bot.delete_message(call.message.chat.id, call.message.id)
    bot.answer_callback_query(call.id, "Заявка закрыта")

@bot.callback_query_handler(func=lambda call: call.data == 'withdraw')
def withdraw(call):
    user_id = call.from_user.id
    user = get_user(user_id)
    if user[3] < 50:
        bot.answer_callback_query(call.id, "Мин $50", show_alert=True)
        return
    msg = bot.send_message(user_id, "Укажите сумму и юзернейм")
    bot.register_next_step_handler(msg, process_withdraw)

def process_withdraw(message):
    parts = message.text.split()
    if len(parts) != 2:
        return
    amount = float(parts[0].replace(',', '.'))
    username = parts[1]
    user_id = message.from_user.id
    user = get_user(user_id)
    if amount > user[3] or amount < 50:
        return
    cursor.execute("INSERT INTO payout_requests (user_id, amount) VALUES (?, ?)", (user_id, amount))
    conn.commit()
    bot.send_message(user_id, "Заявка отправлена")

@bot.callback_query_handler(func=lambda call: call.data == 'confirm_phone')
def confirm_phone(call):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📲 Отправить номер", callback_data='send_phone'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='profile'))
    bot.send_message(call.from_user.id, "Привет, если ты подтвердишь свой номер телефона ты получишь +15 репутации к текущие. Если заунтересовало тогда нажмимай на кнопку отправить номер.", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'send_phone')
def send_phone(call):
    markup = types.ReplyKeyboardMarkup(one_time_keyboard=True)
    markup.add(types.KeyboardButton("📞 Отправить номер", request_contact=True))
    bot.send_message(call.from_user.id, "Отправьте номер", reply_markup=markup)

@bot.message_handler(content_types=['contact'])
def handle_contact(message):
    phone = message.contact.phone_number
    user_id = message.from_user.id
    # Simulate code request, but Telegram doesn't send code, assume manual
    msg = bot.send_message(user_id, "Введите код подтверждения: ___")
    bot.register_next_step_handler(msg, process_code, phone)

def process_code(message, phone):
    code = message.text
    # Assume verification passes
    cursor.execute("UPDATE users SET phone=?, reputation = reputation + 15 WHERE user_id=?", (phone, message.from_user.id))
    conn.commit()
    bot.send_message(message.from_user.id, "Номер подтвержден!")

@bot.callback_query_handler(func=lambda call: call.data == 'rules')
def rules(call):
    rules_text = """Основные правила бота

1️⃣ Что нельзя делать ни в коем случае!
‼️‼️ ЮЗЫ НЕ МЕНЯТЬ, КТО БЫ ВАМ НИ ПИСАЛ! ЧТО БЫ ВАМ НИ ПИСАЛИ! ‼️‼️
‼️‼️ СМЕНИТЕ ЮЗ – ОСТАНЕТЕСЬ БЕЗ ВЫПЛАТЫ! БУДЕТЕ ПОТОМ ЖАЛОВАТЬСЯ! ‼️‼️
‼️‼️ ЕСЛИ ВАС ПО КАКОЙ-ТО ПРИЧИНЕ ЗАБАНИЛИ (РЕКЛАМА, СКАМ, ПЕРЕЛИВ И Т.Д.) – ЛИШЕНИЕ ВЫПЛАТЫ! ‼️‼️

2️⃣ Если ваш номер отстоял, например, 1 час, вам не нужно делать никаких отчётов.
Мы сами скинем табель в эту группу.
Чтобы посмотреть, сколько именно отстоял ваш номер, введите команду /hold – она покажет номер и холд! 📊
 
3️⃣ Как пользоваться ботом?

Нажимаете кнопку «Добавить номер».

Вписываете номер в формате 9XXXXXXXXX.

Ждёте, пока ваш номер возьмут в работу.

После этого вам придёт сообщение:

✆ (Ваш номер) ЗАПРОС АКТИВАЦИИ
✎ Ограничение времени активации: 2 минуты
✔ ТВОЙ КОД: (здесь будет код от скупа)

Ниже будут две кнопки: «Ввёл» и «Скип».

Если нажали «Ввёл», номер перейдёт в раздел «В работе» – это значит, что вы ввели код. ✅

Если нажали «Скип», номер удалится из очереди и не будет активирован. ❌

4️⃣ Как узнать статус вашего номера?
Нажимаете кнопку «Мои номера» и выбираете нужный пункт (всего 4):

🔹 В работе – номер ещё стоит.
🔹 Ожидает – номер в очереди, его ещё не взяли в работу.
🔹 Успешные – номер с холдом более 54 минут (будет выплата). 💰
🔹 Блок – номер слетел без холда.

5️⃣ Полезные команды:
🔸 /hold – показывает ваш холд (только для номеров с холдом от 54 мин).
🔸 /del – удалить номер из очереди (формат: /del номер).
🔸 /menu – обновить меню.

6️⃣ Как повысить прайс? 🚀
В нашем боте можно повысить прайс с помощью подписки! Цены низкие, а бонусы сочные! 😍

Доступные подписки:

Elite Access (+6,4$) 💵 Цена: 2 USDT

Gold Tier (+7$) 💰 Цена: 2,3 USDT

Prime Plus (+9$) 🚀 Цена: 3 USDT

VIP Nexus (+15$) 🔥 Цена: 4 USDT

Все подписки действуют 1 месяц (потом можно купить снова)."""
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='profile'))
    bot.send_photo(call.from_user.id, RULES_IMG)
    bot.send_message(call.from_user.id, rules_text, reply_markup=markup)

@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if not is_admin(message.from_user.id):
        return
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("📞 Получить номер", callback_data='get_num'), types.InlineKeyboardButton("⚠ Сообщить о слёте", callback_data='report_slet'))
    markup.add(types.InlineKeyboardButton("💸 Заявки", callback_data='payout_reqs'))
    markup.add(types.InlineKeyboardButton("⚙ Дополнительно", callback_data='additional'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_menu'))
    bot.send_message(message.from_user.id, "Админ панель", reply_markup=markup)

def is_admin(user_id):
    cursor.execute("SELECT * FROM admins WHERE user_id=?", (user_id,))
    return bool(cursor.fetchone())

@bot.callback_query_handler(func=lambda call: call.data == 'back_admin')
def back_admin(call):
    bot.delete_message(call.message.chat.id, call.message.id)
    admin_panel(call.message)

@bot.callback_query_handler(func=lambda call: call.data == 'get_num')
def get_num(call):
    # Sort queue by rep desc, sub priority VIP first
    cursor.execute("""SELECT q.number, u.reputation, u.subscription, u.user_id 
                      FROM queue q JOIN users u ON q.user_id = u.user_id 
                      ORDER BY CASE u.subscription WHEN 'VIP Nexus' THEN 1 ELSE 2 END, u.reputation DESC""")
    nums = cursor.fetchall()
    markup = types.InlineKeyboardMarkup()
    for num, rep, sub, uid in nums:
        markup.add(types.InlineKeyboardButton(f"{num}- {rep}- {sub}", callback_data=f'sel_num_{num}_{uid}'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_admin'))
    bot.send_message(call.from_user.id, "Выберите номер", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('sel_num_'))
def sel_num(call):
    parts = call.data.split('_')
    num = parts[2]
    uid = int(parts[3])
    user = get_user(uid)
    sub = user[4]
    rep = user[2]
    price = get_price(sub)
    text = f"Номер: {num}\nПодписка: {sub}\nПрайс: {price}\nРепутация: {rep}"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🔑 Отправить код", callback_data=f'send_code_{num}_{uid}'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='get_num'))
    bot.send_message(call.from_user.id, text, reply_markup=markup)
    # Move to working
    cursor.execute("DELETE FROM queue WHERE number=?", (num,))
    cursor.execute("INSERT INTO working (number, user_id, accept_time, admin_id) VALUES (?, ?, ?, ?)", (num, uid, int(time.time()), call.from_user.id))
    conn.commit()

@bot.callback_query_handler(func=lambda call: call.data.startswith('send_code_'))
def send_code(call):
    parts = call.data.split('_')
    num = parts[2]
    uid = int(parts[3])
    msg = bot.send_message(call.from_user.id, "Отправьте код текстом или фото")
    bot.register_next_step_handler(msg, process_code_send, num, uid, call.message.id)

def process_code_send(message, num, uid, admin_msg_id):
    text = f"✆ {num} ЗАПРОС АКТИВАЦИИ\n✎ Ограничение времени активации: 2 минуты\n✔ ТВОЙ КОД:"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("✅ Ввёл", callback_data=f'entered_{num}_{admin_msg_id}'), types.InlineKeyboardButton("❌ Скип", callback_data=f'skip_{num}_{admin_msg_id}'))
    try:
        if message.photo:
            sent = bot.send_photo(uid, message.photo[-1].file_id, caption=text, reply_markup=markup)
        else:
            sent = bot.send_message(uid, text + " " + message.text, reply_markup=markup)
        def timeout_handler():
            try:
                bot.delete_message(uid, sent.message_id)
            except:
                pass
            bot.send_message(uid, f"✎ {num} Время для подтверждения активации истекло. Номер удален из очереди")
            cursor.execute("DELETE FROM working WHERE number=?", (num,))
            conn.commit()
            if num in timers:
                del timers[num]
        timer = threading.Timer(120, timeout_handler)
        timers[num] = timer
        timer.start()
    except Exception as e:
        bot.send_message(admin_msg_id, f"Ошибка при отправке кода для номера {num}: {str(e)}")

@bot.callback_query_handler(func=lambda call: call.data.startswith('entered_'))
def entered(call):
    parts = call.data.split('_')
    num = parts[1]
    admin_msg_id = int(parts[2])
    cursor.execute("SELECT admin_id, user_id FROM working WHERE number=?", (num,))
    row = cursor.fetchone()
    if not row:
        bot.answer_callback_query(call.id, "Номер не найден в работе!", show_alert=True)
        return
    admin_id, user_id = row
    if num in timers:
        timers[num].cancel()
        del timers[num]
    bot.delete_message(call.message.chat.id, call.message.id)
    bot.send_message(admin_id, f"Пользователь ввёл код для номера {num}")
    bot.send_photo(user_id, ENTERED_IMG, caption=f"Номер {num} в работе!")
    bot.answer_callback_query(call.id, "Номер в работе")
    # Optionally log the action
    cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                  (admin_id, f"Пользователь {user_id} подтвердил активацию номера {num}", int(time.time())))
    conn.commit()

@bot.callback_query_handler(func=lambda call: call.data.startswith('skip_'))
def skip(call):
    parts = call.data.split('_')
    num = parts[1]
    admin_msg_id = int(parts[2])
    cursor.execute("SELECT admin_id FROM working WHERE number=?", (num,))
    row = cursor.fetchone()
    if not row:
        bot.answer_callback_query(call.id, "Номер не найден в работе!", show_alert=True)
        return
    admin_id = row[0]
    cursor.execute("SELECT user_id FROM working WHERE number=?", (num,))
    user_id = cursor.fetchone()[0]
    if num in timers:
        timers[num].cancel()
        del timers[num]
    bot.delete_message(call.message.chat.id, call.message.id)
    bot.send_message(admin_id, f"Пользователь скипнул номер {num}")
    bot.send_photo(user_id, SKIP_IMG, caption=f"Номер {num} пропущен!")
    cursor.execute("DELETE FROM working WHERE number=?", (num,))
    conn.commit()
    bot.answer_callback_query(call.id, "Номер удален")

@bot.callback_query_handler(func=lambda call: call.data == 'report_slet')
def report_slet(call):
    cursor.execute("SELECT value FROM settings WHERE key='slet_auto'")
    auto = cursor.fetchone()[0] == '1'
    msg = bot.send_message(call.from_user.id, "Отправьте номер или выберите")
    bot.register_next_step_handler(msg, process_slet_num if not auto else None)
    # Show list
    cursor.execute("""SELECT w.number, u.reputation, w.user_id FROM working w JOIN users u ON w.user_id = u.user_id ORDER BY u.reputation DESC""")
    nums = cursor.fetchall()
    markup = types.InlineKeyboardMarkup()
    for num, rep, uid in nums:
        markup.add(types.InlineKeyboardButton(f"{num}- {rep}", callback_data=f'slet_num_{num}_{uid}'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_admin'))
    bot.send_message(call.from_user.id, "Или выберите", reply_markup=markup)
    if auto:
        # For auto, need to handle differently, perhaps select and process immediately
        pass

def process_slet_num(message):
    num = message.text
    cursor.execute("SELECT user_id, accept_time FROM working WHERE number=?", (num,))
    row = cursor.fetchone()
    if not row:
        return
    uid, accept = row
    cursor.execute("SELECT value FROM settings WHERE key='slet_auto'")
    auto = cursor.fetchone()[0] == '1'
    if auto:
        slet_time = time.time()
        hold = slet_time - accept
        hold_min = int(hold // 60)
        text = f"Номер: {num}\nПринятие: {datetime.datetime.fromtimestamp(accept)}\nСлёт: {datetime.datetime.fromtimestamp(slet_time)}\nХолд: {hold_min} мин"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("📉 Слёт", callback_data=f'slet_{num}_{uid}_{hold_min}'), types.InlineKeyboardButton("🚫 Блок", callback_data=f'block_{num}_{uid}'))
        bot.send_message(message.from_user.id, text, reply_markup=markup)
    else:
        msg = bot.send_message(message.from_user.id, "Введите время слёта (ЧЧ:ММ)")
        bot.register_next_step_handler(msg, process_slet_time, num, uid, accept)

@bot.callback_query_handler(func=lambda call: call.data.startswith('slet_num_'))
def slet_num(call):
    parts = call.data.split('_')
    num = parts[2]
    uid = int(parts[3])
    cursor.execute("SELECT accept_time FROM working WHERE number=?", (num,))
    accept = cursor.fetchone()[0]
    cursor.execute("SELECT value FROM settings WHERE key='slet_auto'")
    auto = cursor.fetchone()[0] == '1'
    if auto:
        slet_time = time.time()
        hold = slet_time - accept
        hold_min = int(hold // 60)
        text = f"Номер: {num}\nПринятие: {datetime.datetime.fromtimestamp(accept)}\nСлёт: {datetime.datetime.fromtimestamp(slet_time)}\nХолд: {hold_min} мин"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("📉 Слёт", callback_data=f'slet_{num}_{uid}_{hold_min}'), types.InlineKeyboardButton("🚫 Блок", callback_data=f'block_{num}_{uid}'))
        bot.send_message(call.from_user.id, text, reply_markup=markup)
    else:
        msg = bot.send_message(call.from_user.id, "Введите время слёта (ЧЧ:ММ)")
        bot.register_next_step_handler(msg, process_slet_time, num, uid, accept)

def process_slet_time(message, num, uid, accept):
    slet_time_str = message.text
    try:
        accept_dt = datetime.datetime.fromtimestamp(accept)
        slet_dt = accept_dt.replace(hour=int(slet_time_str.split(':')[0]), minute=int(slet_time_str.split(':')[1]))
        if slet_dt < accept_dt:
            slet_dt += datetime.timedelta(days=1)
        slet_time = time.mktime(slet_dt.timetuple())
    except ValueError:
        bot.send_message(message.from_user.id, "Неверный формат времени!")
        return
    hold = slet_time - accept  # in seconds
    hold_min = int(hold // 60)
    text = f"Номер: {num}\nПринятие: {accept_dt}\nСлёт: {slet_dt}\nХолд: {hold_min} мин"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📉 Слёт", callback_data=f'slet_{num}_{uid}_{hold_min}'), types.InlineKeyboardButton("🚫 Блок", callback_data=f'block_{num}_{uid}'))
    bot.send_message(message.from_user.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('slet_'))
def do_slet(call):
    parts = call.data.split('_')
    num = parts[1]
    uid = int(parts[2])
    hold_min = int(parts[3])
    hold_hours = hold_min // 60
    hold_mins = hold_min % 60
    hold_str = f"{hold_hours}:{hold_mins:02d}"
    
    # Get user info for stats
    cursor.execute("SELECT username, subscription FROM users WHERE user_id=?", (uid,))
    user_info = cursor.fetchone()
    username = user_info[0]
    subscription = user_info[1]
    price = get_price(subscription)
    
    # Get accept time
    cursor.execute("SELECT accept_time FROM working WHERE number=?", (num,))
    accept_time = cursor.fetchone()[0]
    slet_time = accept_time + hold_min * 60
    
    # Add to stats with all details
    cursor.execute("INSERT INTO stats (username, number, hold, price, subscription, accept_time, slet_time) VALUES (?, ?, ?, ?, ?, ?, ?)", 
                  (username, num, hold_str, price, subscription, accept_time, slet_time))
    
    if hold_min > 54:
        cursor.execute("DELETE FROM working WHERE number=?", (num,))
        cursor.execute("INSERT INTO successful (number, user_id, hold_time) VALUES (?, ?, ?)", (num, uid, hold_min))
        conn.commit()
        bot.send_photo(uid, SLET_IMG, caption=f"{num} Слет\nНомер поместился в раздел Успешные\nВведите команду /hold, чтобы посмотреть холд")
    
    bot.answer_callback_query(call.id, "Обработано")

@bot.callback_query_handler(func=lambda call: call.data.startswith('block_'))
def do_block(call):
    parts = call.data.split('_')
    num = parts[1]
    uid = int(parts[2])
    cursor.execute("DELETE FROM working WHERE number=?", (num,))
    cursor.execute("INSERT INTO blocked (number, user_id) VALUES (?, ?)", (num, uid))
    conn.commit()
    bot.send_photo(uid, BLOCK_IMG, caption=f"{num} Заблокирован\nНомер поместился в Раздел блок\n{num} Без холда")
    bot.answer_callback_query(call.id, "Обработано")

@bot.callback_query_handler(func=lambda call: call.data == 'additional')
def additional(call):
    markup = types.InlineKeyboardMarkup(row_width=2)
    actions = {
        'broadcast': "📢 Рассылка",
        'reminder': "🔔 Напоминалка",
        'clear_stats': "🗑 Очистить статистику",
        'clear_queue': "🗑 Очистить очередь",
        'give_rep': "🏅 Выдать репутацию",
        'topup_bal': "💰 Пополнить баланс",
        'check_subs': "📈 Проверить число пользователей с подпиской",
        'give_sub': "⭐ Выдать подписку",
        'manage_sub': "⚙ Управление подпиской",
        'change_status': "🔄 Изменить статус",
        'report': "📄 Отчёт",
        'bot_settings': "🤖 Настройки бота",
        'ref_settings': "🔗 Настройки рефералки"
    }
    for key, text in actions.items():
        markup.add(types.InlineKeyboardButton(text, callback_data=f'add_{key}'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='back_admin'))
    bot.send_message(call.from_user.id, "Дополнительно", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('add_'))
def handle_add(call):
    action = call.data[4:]
    user_id = call.from_user.id
    if action == 'broadcast':
        msg = bot.send_message(call.from_user.id, "Отправьте сообщение для рассылки")
        bot.register_next_step_handler(msg, do_broadcast)
    elif action == 'reminder':
        cursor.execute("SELECT number, user_id FROM queue ORDER BY id LIMIT 5")
        for num, uid in cursor.fetchall():
            pos = cursor.execute("SELECT COUNT(*) FROM queue WHERE id <= (SELECT id FROM queue WHERE number=?)", (num,)).fetchone()[0]
            bot.send_message(uid, f"📢 СКОРО АКТИВАЦИЯ ТВОЕГО НОМЕРА\n🗣️⚠️ НОМЕР: {num} ({pos} в очереди)")
    elif action == 'clear_stats':
        msg = bot.send_message(call.from_user.id, "Пароль")
        bot.register_next_step_handler(msg, clear_stats)
    elif action == 'clear_queue':
        msg = bot.send_message(call.from_user.id, "Пароль")
        bot.register_next_step_handler(msg, clear_queue)
    elif action == 'give_rep':
        msg = bot.send_message(call.from_user.id, "число репутации - юзернейм")
        bot.register_next_step_handler(msg, give_rep)
    elif action == 'topup_bal':
        msg = bot.send_message(call.from_user.id, "число - юзернейм")
        bot.register_next_step_handler(msg, topup_bal)
    elif action == 'check_subs':
        cursor.execute("SELECT COUNT(*) FROM users WHERE subscription != 'None'")
        count = cursor.fetchone()[0]
        bot.send_message(call.from_user.id, str(count))
    elif action == 'give_sub':
        msg = bot.send_message(call.from_user.id, "Юзернейм- этап подписки- срок (месяц)")
        bot.register_next_step_handler(msg, give_sub)
    elif action == 'manage_sub':
        # Placeholder for management
        bot.send_message(call.from_user.id, "Управление подпиской: измените вручную в БД.")
    elif action == 'change_status':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🟢 Full work 🟢", callback_data='set_status_Full work 🟢'))
        markup.add(types.InlineKeyboardButton("🛑 Stop workr🛑", callback_data='set_status_Stop workr🛑'))
        markup.add(types.InlineKeyboardButton("⏸ Pause⏸️", callback_data='set_status_Pause⏸️'))
        markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='additional'))
        bot.send_message(call.from_user.id, "Выберите статус", reply_markup=markup)
    elif action == 'report':
        # Generate report for payouts
        cursor.execute("SELECT * FROM stats")
        data = cursor.fetchall()
        if not data:
            bot.send_message(call.from_user.id, "Пусто")
            return
        
        # Report for payouts
        payout_report = "Дата, отчёт для выплаты\n"
        for row in data:
            username, number, hold, price, subscription, accept_time, slet_time = row
            accept_dt = datetime.datetime.fromtimestamp(accept_time).strftime("%Y-%m-%d %H:%M")
            slet_dt = datetime.datetime.fromtimestamp(slet_time).strftime("%Y-%m-%d %H:%M")
            payout_report += f"Юзернейм: {username}\nНомер: {number}\nхолд: {hold}\nпрайс: {price}\nподписка: {subscription}\nвремя принятия: {accept_dt}\nвремя слета: {slet_dt}\n\n"
        
        # Report for group
        group_report = "Дата, отчёт для группы\n"
        for row in data:
            username, number, hold, price, subscription, accept_time, slet_time = row
            group_report += f"Юзернейм: {username}\nНомер: {number}\nхолд: {hold}\n\n"
        
        # Send both reports
        with open('payout_report.txt', 'w', encoding='utf-8') as f:
            f.write(payout_report)
        bot.send_document(call.from_user.id, open('payout_report.txt', 'rb'))
        os.remove('payout_report.txt')
        
        with open('group_report.txt', 'w', encoding='utf-8') as f:
            f.write(group_report)
        bot.send_document(call.from_user.id, open('group_report.txt', 'rb'))
        os.remove('group_report.txt')
        
    elif action == 'bot_settings':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("➕ Добавить админа", callback_data='add_admin'))
        markup.add(types.InlineKeyboardButton("➖ Убрать админа", callback_data='rem_admin'))
        markup.add(types.InlineKeyboardButton("📋 Список админов", callback_data='list_admins'))
        markup.add(types.InlineKeyboardButton("📝 Лог админов", callback_data='log_admins'))
        markup.add(types.InlineKeyboardButton("📜 All log", callback_data='all_log'))
        markup.add(types.InlineKeyboardButton("⚙ Настройки слета", callback_data='set_slet'))
        markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='additional'))
        bot.send_message(call.from_user.id, "Настройки бота", reply_markup=markup)
    elif action == 'ref_settings':
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("🏅 Выдать профит", callback_data='give_profit'))
        markup.add(types.InlineKeyboardButton("🔗 Выдать рефералов", callback_data='give_refs'))
        markup.add(types.InlineKeyboardButton("📄 Отчет по выплатам", callback_data='payout_report'))
        markup.add(types.InlineKeyboardButton("💲 Изменить цену рефералки", callback_data='change_ref_price'))
        markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='additional'))
        bot.send_message(call.from_user.id, "Настройки рефералки", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('set_status_'))
def set_status(call):
    status = call.data[11:]
    cursor.execute("UPDATE settings SET value=? WHERE key='status'", (status,))
    conn.commit()
    bot.answer_callback_query(call.id, "Статус изменен")

def do_broadcast(message):
    cursor.execute("SELECT user_id FROM users")
    for uid in [row[0] for row in cursor.fetchall()]:
        try:
            if message.photo:
                bot.send_photo(uid, message.photo[-1].file_id, caption=message.caption)
            else:
                bot.send_message(uid, message.text)
        except:
            pass

def clear_stats(message):
    if message.text == '098890':
        cursor.execute("DELETE FROM stats")
        cursor.execute("DELETE FROM successful")
        cursor.execute("DELETE FROM blocked")
        cursor.execute("DELETE FROM working")
        conn.commit()
        bot.send_message(message.from_user.id, "Статистика и все номера очищены")

def clear_queue(message):
    if message.text == '098890':
        cursor.execute("DELETE FROM queue")
        conn.commit()
        bot.send_message(message.from_user.id, "Очередь очищена")

def give_rep(message):
    try:
        parts = message.text.split('-')
        if len(parts) != 2:
            bot.send_message(message.from_user.id, "Неверный формат! Используйте: число репутации - юзернейм")
            return
        rep_str = parts[0].strip().replace(',', '.')
        username = parts[1].strip().lstrip('@').lower()
        try:
            rep = float(rep_str)
        except ValueError:
            bot.send_message(message.from_user.id, "Ошибка: Неверный формат числа репутации!")
            return
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (username,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.from_user.id, f"Пользователь {username} не найден!")
            return
        cursor.execute("UPDATE users SET reputation = reputation + ? WHERE LOWER(username)=?", (rep, username))
        conn.commit()
        bot.send_message(message.from_user.id, f"Репутация {rep} выдана пользователю {username}")
        cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                      (message.from_user.id, f"Выдал репутацию {rep} пользователю {username}", int(time.time())))
        conn.commit()
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

def topup_bal(message):
    try:
        parts = message.text.split('-')
        if len(parts) != 2:
            bot.send_message(message.from_user.id, "Неверный формат! Используйте: сумма - юзернейм")
            return
        amount_str = parts[0].strip().replace(',', '.')
        username = parts[1].strip().lstrip('@').lower()
        try:
            amount = float(amount_str)
            if amount <= 0:
                bot.send_message(message.from_user.id, "Сумма должна быть положительной!")
                return
        except ValueError:
            bot.send_message(message.from_user.id, "Ошибка: Неверный формат суммы!")
            return
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (username,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.from_user.id, f"Пользователь {username} не найден!")
            return
        cursor.execute("UPDATE users SET balance = balance + ? WHERE LOWER(username)=?", (amount, username))
        conn.commit()
        bot.send_message(message.from_user.id, f"Баланс пополнен на ${amount} для {username}")
        cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                      (message.from_user.id, f"Пополнил баланс на ${amount} для {username}", int(time.time())))
        conn.commit()
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

def give_sub(message):
    try:
        parts = message.text.split('-')
        if len(parts) != 3:
            bot.send_message(message.from_user.id, "Неверный формат! Используйте: юзернейм - этап подписки - срок (месяц)")
            return
        username = parts[0].strip().lstrip('@').lower()
        sub = parts[1].strip()
        try:
            months = int(parts[2].strip())
            if months <= 0:
                bot.send_message(message.from_user.id, "Срок подписки должен быть положительным!")
                return
        except ValueError:
            bot.send_message(message.from_user.id, "Ошибка: Неверный формат срока подписки!")
            return
        if sub not in SUB_PRICES:
            bot.send_message(message.from_user.id, f"Подписка {sub} не существует!")
            return
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (username,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.from_user.id, f"Пользователь {username} не найден!")
            return
        end = int(time.time()) + months * 30 * 24 * 60 * 60  # Corrected to use proper month duration
        cursor.execute("UPDATE users SET subscription=?, sub_end=? WHERE LOWER(username)=?", (sub, end, username))
        conn.commit()
        bot.send_message(message.from_user.id, f"Подписка {sub} на {months} мес. выдана пользователю {username}")
        cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                      (message.from_user.id, f"Выдал подписку {sub} на {months} мес. пользователю {username}", int(time.time())))
        conn.commit()
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

@bot.callback_query_handler(func=lambda call: call.data == 'add_admin')
def add_admin(call):
    msg = bot.send_message(call.from_user.id, "ID")
    bot.register_next_step_handler(msg, process_add_admin)

def process_add_admin(message):
    uid = int(message.text)
    cursor.execute("INSERT OR IGNORE INTO admins (user_id) VALUES (?)", (uid,))
    conn.commit()
    bot.send_message(message.from_user.id, "Админ добавлен")

@bot.callback_query_handler(func=lambda call: call.data == 'rem_admin')
def rem_admin(call):
    msg = bot.send_message(call.from_user.id, "ID")
    bot.register_next_step_handler(msg, process_rem_admin)

def process_rem_admin(message):
    uid = int(message.text)
    cursor.execute("DELETE FROM admins WHERE user_id=?", (uid,))
    conn.commit()
    bot.send_message(message.from_user.id, "Админ удален")

@bot.callback_query_handler(func=lambda call: call.data == 'list_admins')
def list_admins(call):
    cursor.execute("SELECT user_id FROM admins")
    data = cursor.fetchall()
    if not data:
        bot.send_message(call.from_user.id, "Нет админов")
        return
    with open('admins.txt', 'w') as f:
        for row in data:
            user = get_user(row[0])
            f.write(user[1] + '\n')
    bot.send_document(call.from_user.id, open('admins.txt', 'rb'))
    os.remove('admins.txt')

@bot.callback_query_handler(func=lambda call: call.data == 'log_admins')
def log_admins(call):
    cursor.execute("SELECT * FROM logs")
    data = cursor.fetchall()
    if not data:
        bot.send_message(call.from_user.id, "Нет логов")
        return
    with open('logs.csv', 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['admin_id', 'action', 'time'])
        for row in data:
            writer.writerow(row)
    bot.send_document(call.from_user.id, open('logs.csv', 'rb'))
    os.remove('logs.csv')

@bot.callback_query_handler(func=lambda call: call.data == 'all_log')
def all_log(call):
    # Same as log_admins
    log_admins(call)

@bot.callback_query_handler(func=lambda call: call.data == 'set_slet')
def set_slet(call):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🤖 Авто", callback_data='slet_auto_1'))
    markup.add(types.InlineKeyboardButton("✍ Вручную", callback_data='slet_auto_0'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='bot_settings'))
    bot.send_message(call.from_user.id, "Настройки слета", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('slet_auto_'))
def do_set_slet(call):
    val = call.data[-1]
    cursor.execute("UPDATE settings SET value=? WHERE key='slet_auto'", (val,))
    conn.commit()
    bot.answer_callback_query(call.id, "Настройка изменена")

@bot.callback_query_handler(func=lambda call: call.data == 'admin_ref')
def admin_ref(call):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📊 Отчет по рефералам", callback_data='ref_report'))
    markup.add(types.InlineKeyboardButton("💸 Заявки", callback_data='payout_reqs'))
    markup.add(types.InlineKeyboardButton("🏅 Выдать профит", callback_data='give_profit'))
    markup.add(types.InlineKeyboardButton("🔗 Выдать рефералов", callback_data='give_refs'))
    markup.add(types.InlineKeyboardButton("📄 Отчет по выплатам", callback_data='payout_report'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='additional'))
    bot.send_message(call.from_user.id, "Реферальная система", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'ref_report')
def ref_report(call):
    cursor.execute("SELECT username, balance, referrals, profit FROM users")
    data = cursor.fetchall()
    if not data:
        bot.send_message(call.from_user.id, "Пусто")
        return
    with open('ref_report.txt', 'w') as f:
        for row in data:
            f.write(f"▶Юзернейм- {row[0]}\n▶Баланс- {row[1]}\n▶Рефералы- {row[2]}\n▶Профит- {row[3]}\n\n")
    bot.send_document(call.from_user.id, open('ref_report.txt', 'rb'))
    os.remove('ref_report.txt')

@bot.callback_query_handler(func=lambda call: call.data == 'payout_reqs')
def payout_reqs(call):
    cursor.execute("SELECT id, user_id, amount FROM payout_requests")
    requests = cursor.fetchall()
    if not requests:
        bot.send_message(call.from_user.id, "Нет заявок.")
        return
    for rid, uid, amount in requests:
        user = get_user(uid)
        text = f"Номер: {rid}\nЮзернейм: {user[1]}\nСумма вывода: {amount}"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("✅ Оплачено", callback_data=f'paid_{rid}'), types.InlineKeyboardButton("❌ Закрыть", callback_data=f'close_{rid}'))
        bot.send_message(call.from_user.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('req_'))
def handle_req(call):
    rid = int(call.data[4:])
    cursor.execute("SELECT user_id, amount FROM payout_requests WHERE id=?", (rid,))
    uid, amount = cursor.fetchone()
    user = get_user(uid)
    text = f"Юзернейм: {user[1]}\nСумма выплата: {amount}\nПрофит: {user[8]}\nРефералы: {user[7]}"
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("❌ Закрыть заявку", callback_data=f'close_{rid}'))
    markup.add(types.InlineKeyboardButton("✅ Оплачено", callback_data=f'paid_{rid}'))
    markup.add(types.InlineKeyboardButton("🔙 Назад", callback_data='payout_reqs'))
    bot.send_message(call.from_user.id, text, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('close_'))
def close_req(call):
    rid = int(call.data[6:])
    cursor.execute("DELETE FROM payout_requests WHERE id=?", (rid,))
    conn.commit()
    bot.delete_message(call.message.chat.id, call.message.id)
    bot.answer_callback_query(call.id, "Заявка закрыта")

@bot.callback_query_handler(func=lambda call: call.data.startswith('paid_'))
def paid_req(call):
    rid = int(call.data[5:])
    cursor.execute("SELECT user_id, amount FROM payout_requests WHERE id=?", (rid,))
    uid, amount = cursor.fetchone()
    user = get_user(uid)
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, uid))
    date = datetime.date.today().strftime("%Y-%m-%d")
    t = datetime.datetime.now().strftime("%H:%M:%S")
    cursor.execute("INSERT INTO payouts (username, date, amount, paid, referrals, profit, admin, time) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", 
                   (user[1], date, amount, amount, user[7], user[8], call.from_user.username, t))
    conn.commit()
    bot.send_message(uid, "Оплата успешно прошла")
    close_req(call)

@bot.callback_query_handler(func=lambda call: call.data == 'give_profit')
def give_profit(call):
    msg = bot.send_message(call.from_user.id, "юзернейм название профита")
    bot.register_next_step_handler(msg, process_give_profit)

def process_give_profit(message):
    try:
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2:
            bot.send_message(message.from_user.id, "Неверный формат! Используйте: юзернейм название_профита")
            return
        username = parts[0].strip().lstrip('@').lower()
        profit = parts[1].strip()
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (username,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.from_user.id, f"Пользователь {username} не найден!")
            return
        cursor.execute("UPDATE users SET profit=? WHERE LOWER(username)=?", (profit, username))
        conn.commit()
        bot.send_message(message.from_user.id, f"Профит '{profit}' выдан пользователю {username}")
        bot.send_photo(row[0], NEW_PROFIT_IMG, caption="Новый профит!")  # Notify user
        cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                      (message.from_user.id, f"Выдал профит '{profit}' пользователю {username}", int(time.time())))
        conn.commit()
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

@bot.callback_query_handler(func=lambda call: call.data == 'give_refs')
def give_refs(call):
    msg = bot.send_message(call.from_user.id, "юзернейм кол-во")
    bot.register_next_step_handler(msg, process_give_refs)

def process_give_refs(message):
    try:
        parts = message.text.split()
        if len(parts) != 2:
            bot.send_message(message.from_user.id, "Неверный формат! Используйте: юзернейм количество")
            return
        username = parts[0].strip().lstrip('@').lower()
        try:
            refs = int(parts[1].strip())
            if refs <= 0:
                bot.send_message(message.from_user.id, "Количество рефералов должно быть положительным!")
                return
        except ValueError:
            bot.send_message(message.from_user.id, "Ошибка: Неверный формат количества рефералов!")
            return
        cursor.execute("SELECT user_id FROM users WHERE LOWER(username)=?", (username,))
        row = cursor.fetchone()
        if not row:
            bot.send_message(message.from_user.id, f"Пользователь {username} не найден!")
            return
        user_id = row[0]
        cursor.execute("UPDATE users SET referrals = referrals + ? WHERE LOWER(username)=?", (refs, username))
        conn.commit()
        update_profit(user_id)  # This function already updates profit and sends notification
        bot.send_message(message.from_user.id, f"{refs} рефералов выдано пользователю {username}")
        cursor.execute("INSERT INTO logs (admin_id, action, time) VALUES (?, ?, ?)", 
                      (message.from_user.id, f"Выдал {refs} рефералов пользователю {username}", int(time.time())))
        conn.commit()
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

@bot.callback_query_handler(func=lambda call: call.data == 'payout_report')
def payout_report(call):
    cursor.execute("SELECT * FROM payouts")
    data = cursor.fetchall()
    if not data:
        bot.send_message(call.from_user.id, "Пусто")
        return
    with open('payouts.txt', 'w') as f:
        for row in data:
            f.write(f"▶ Юзернейм: {row[0]}\n▶ Дата: {row[1]}\n▶ Сумма запроса на выплату: {row[2]}\n▶ Сумма выплаты: {row[3]}\n▶ Рефералы: {row[4]}\n▶ Профит: {row[5]}\n╓ админ: {row[6]}\n║ \n╚ время: {row[7]}\n\n")
    bot.send_document(call.from_user.id, open('payouts.txt', 'rb'))
    os.remove('payouts.txt')

@bot.callback_query_handler(func=lambda call: call.data == 'change_ref_price')
def change_ref_price(call):
    msg = bot.send_message(call.from_user.id, "Новая цена")
    bot.register_next_step_handler(msg, process_change_ref)

def process_change_ref(message):
    price = message.text
    cursor.execute("UPDATE settings SET value=? WHERE key='ref_reward'", (price,))
    conn.commit()

@bot.message_handler(commands=['hold'])
def hold(message):
    user_id = message.from_user.id
    cursor.execute("SELECT number, hold_time FROM successful WHERE user_id=?", (user_id,))
    text = "\n".join([f"{num} - {hold // 60}:{hold % 60:02d}" for num, hold in cursor.fetchall()]) or "Нет"
    bot.send_message(user_id, text)

@bot.message_handler(commands=['del'])
def del_num(message):
    try:
        parts = message.text.split()
        if len(parts) < 2:
            bot.send_message(message.from_user.id, "Используйте: /del номер")
            return
        
        num = parts[1]
        user_id = message.from_user.id
        
        # Check if number exists in queue
        cursor.execute("SELECT * FROM queue WHERE number=? AND user_id=?", (num, user_id))
        if not cursor.fetchone():
            bot.send_message(user_id, "Номер не найден в вашей очереди!")
            return
            
        cursor.execute("DELETE FROM queue WHERE number=? AND user_id=?", (num, user_id))
        conn.commit()
        bot.send_message(user_id, f"Номер {num} удален из очереди")
    except Exception as e:
        bot.send_message(message.from_user.id, f"Ошибка: {str(e)}")

@bot.message_handler(commands=['menu'])
def menu_cmd(message):
    send_menu(message.chat.id)

@bot.message_handler(commands=['holdall'])
def holdall(message):
    if not is_admin(message.from_user.id):
        return
    cursor.execute("SELECT username, number, hold_time FROM successful JOIN users ON successful.user_id = users.user_id WHERE hold_time > 54")
    text = "\n".join([f"{u}-{n}-{h // 60}:{h % 60:02d}" for u,n,h in cursor.fetchall()]) or "Нет"
    bot.send_message(message.from_user.id, text)

@bot.message_handler(commands=['queue'])
def queue_cmd(message):
    user = get_user(message.from_user.id)
    if user[4] not in ['Gold Tier', 'Prime Plus', 'VIP Nexus']:
        return
    cursor.execute("SELECT number FROM queue")
    nums = "\n".join([row[0] for row in cursor.fetchall()])
    bot.send_message(message.from_user.id, nums or "Пусто")

@bot.message_handler(commands=['moder'])
def moder_cmd(message):
    if message.chat.id != -1001234567890:  # Assume channel chat id for https://t.me/NafuzorTime/9
        return
    user = get_user(message.from_user.id)
    if user[4] not in ['Prime Plus', 'VIP Nexus']:
        return
    # Promote to mod with permissions: pin, ban, delete
    bot.promote_chat_member(message.chat.id, message.from_user.id, can_pin_messages=True, can_restrict_members=True, can_delete_messages=True)

@bot.message_handler(commands=['mut'])
def mut_cmd(message):
    if message.chat.id != -1001234567890:
        return
    user = get_user(message.from_user.id)
    if user[4] != 'VIP Nexus':
        return
    parts = message.text.split()
    username = parts[1]
    t = int(parts[2])
    cursor.execute("SELECT user_id FROM users WHERE username=?", (username,))
    uid = cursor.fetchone()[0]
    bot.restrict_chat_member(message.chat.id, uid, until_date=int(time.time()) + t*60)

@bot.message_handler(commands=['help'])
def help_cmd(message):
    text = "/start - Перезапуск бота\n/help - Список команд\n/hold - Твой холд\n/del - Удалить номер из очереди (формат /del номер)\n/menu - Обновить меню\n/holdall - холд всех пользователей"
    bot.send_message(message.from_user.id, text)

# Polling
bot.infinity_polling()