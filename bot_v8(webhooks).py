import telebot
from flask import Flask, request
import yt_dlp
import requests
import os
import subprocess
import psycopg2
from dotenv import load_dotenv

load_dotenv()

# ================= НАСТРОЙКИ =================
TOKEN = os.getenv('TOKEN')
# ID админа конвертируем в число, так как из .env всё приходит строкой
ADMIN_ID = int(os.getenv('ADMIN_ID', 0)) 
DB_URL = os.getenv('DB_URL')
SIGNATURE = os.getenv('SIGNATURE')
APP_URL = os.getenv('APP_URL')
# =============================================

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS users (id BIGINT PRIMARY KEY)')
    c.execute('CREATE TABLE IF NOT EXISTS channels (username TEXT PRIMARY KEY)')
    conn.commit()
    conn.close()

def add_user(user_id):
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('INSERT INTO users (id) VALUES (%s) ON CONFLICT (id) DO NOTHING', (user_id,))
    conn.commit()
    conn.close()

def remove_user(user_id):
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('DELETE FROM users WHERE id = %s', (user_id,))
    conn.commit()
    conn.close()

def get_all_users():
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('SELECT id FROM users')
    users = [row[0] for row in c.fetchall()]
    conn.close()
    return users

def get_channels():
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('SELECT username FROM channels')
    channels = [row[0] for row in c.fetchall()]
    conn.close()
    return channels

def add_channel(username):
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('INSERT INTO channels (username) VALUES (%s) ON CONFLICT (username) DO NOTHING', (username,))
    conn.commit()
    conn.close()

def remove_channel(username):
    conn = psycopg2.connect(DB_URL)
    c = conn.cursor()
    c.execute('DELETE FROM channels WHERE username = %s', (username,))
    conn.commit()
    conn.close()

try:
    init_db()
except Exception as e:
    print(f"Ошибка БД: {e}")

# --- ПРОВЕРКА ПОДПИСКИ ---
def get_missing_channels(user_id):
    channels = get_channels()
    missing = []
    
    for channel in channels:
        try:
            member = bot.get_chat_member(channel, user_id)
            if member.status not in ['member', 'administrator', 'creator']:
                missing.append(channel)
        except Exception as e:
            print(f"Ошибка проверки {channel}: {e}")
            missing.append(channel) # Если ошибка, считаем, что юзера там нет
            
    return missing

def get_sub_keyboard(missing_channels):
    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    for channel in missing_channels:
        url = f"https://t.me/{channel.replace('@', '')}"
        markup.add(telebot.types.InlineKeyboardButton(text=f"Подписаться на {channel}", url=url))
    markup.add(telebot.types.InlineKeyboardButton(text="✅ Я подписался", callback_data="check_sub_btn"))
    return markup

@bot.callback_query_handler(func=lambda call: call.data == "check_sub_btn")
def sub_btn_callback(call):
    # Гасим загрузку кнопки
    try:
        bot.answer_callback_query(call.id)
    except:
        pass

    try:
        missing_channels = get_missing_channels(call.from_user.id)
        
        if not missing_channels:
            # Подписан везде
            bot.delete_message(call.message.chat.id, call.message.message_id)
            bot.send_message(call.message.chat.id, "✅ Доступ открыт! Скидывай ссылку.")
        else:
            # Обновляем текст и оставляем кнопки только тех каналов, где его еще нет
            bot.edit_message_text(
                "❌ Ты подписался не на все каналы!\nОсталось подписаться на эти:",
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=get_sub_keyboard(missing_channels)
            )
    except Exception as e:
        print(f"Ошибка в кнопке подписки: {e}")

def validate_user(message):
    add_user(message.chat.id)
    missing_channels = get_missing_channels(message.chat.id)
    
    if missing_channels:
        bot.send_message(
            message.chat.id, 
            "Для работы с ботом нужна подписка на эти каналы:", 
            reply_markup=get_sub_keyboard(missing_channels)
        )
        return False
    return True

@bot.my_chat_member_handler()
def handle_user_block(message: telebot.types.ChatMemberUpdated):
    # 'kicked' означает, что человек заблокировал бота
    if message.new_chat_member.status == 'kicked':
        remove_user(message.chat.id)
        print(f"Юзер {message.chat.id} заблокировал бота и удален из базы.")

# --- АДМИНКА ---
# BROADCAST_STATE = False
# BROADCAST_MESSAGES = []
# CHANNEL_STATE = None # Может быть 'add' или 'remove'

# def get_admin_keyboard():
#     markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
#     markup.row("📊 Статистика", "📢 Рассылка")
#     markup.row("⚙️ Каналы")
#     return markup

# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "📊 Статистика")
# @bot.message_handler(commands=['stat'])
# def admin_stat(message):
#     users = get_all_users()
#     bot.reply_to(message, f"Пользователей: {len(users)}")

# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "📢 Рассылка")
# def start_broadcast(message):
#     global BROADCAST_STATE, BROADCAST_MESSAGES, CHANNEL_STATE
#     BROADCAST_STATE = True
#     BROADCAST_MESSAGES = []
#     CHANNEL_STATE = None
    
#     markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
#     markup.add("▶️ Отправить всем", "❌ Отмена")
#     bot.reply_to(message, "Скидывай контент, затем жми 'Отправить всем'.", reply_markup=markup)

# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "⚙️ Каналы")
# def manage_channels_menu(message):
#     global BROADCAST_STATE
#     BROADCAST_STATE = False
    
#     channels = get_channels()
#     text = "Рекламные каналы:\n" + ("\n".join(channels) if channels else "Пусто")
    
#     markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
#     markup.row("➕ Добавить канал", "➖ Удалить канал")
#     markup.row("🔙 Назад")
#     bot.reply_to(message, text, reply_markup=markup)

# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text in ["➕ Добавить канал", "➖ Удалить канал"])
# def channel_action_start(message):
#     global CHANNEL_STATE
#     if message.text == "➕ Добавить канал":
#         CHANNEL_STATE = 'add'
#         bot.reply_to(message, "Пришли юзернейм (например @mychannel). Бот должен быть там админом!")
#     else:
#         CHANNEL_STATE = 'remove'
#         bot.reply_to(message, "Пришли юзернейм для удаления.")

# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "🔙 Назад")
# def back_to_main(message):
#     global CHANNEL_STATE
#     CHANNEL_STATE = None
#     bot.reply_to(message, "Главное меню", reply_markup=get_admin_keyboard())

# # Обработка ввода для каналов
# @bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and CHANNEL_STATE in ['add', 'remove'])
# def process_channel_input(message):
#     global CHANNEL_STATE
#     username = message.text.strip()
    
#     if not username.startswith('@'):
#         bot.reply_to(message, "Ошибка: юзернейм должен начинаться с @")
#         return

#     if CHANNEL_STATE == 'add':
#         add_channel(username)
#         bot.reply_to(message, f"Канал {username} добавлен!", reply_markup=get_admin_keyboard())
#     else:
#         remove_channel(username)
#         bot.reply_to(message, f"Канал {username} удален!", reply_markup=get_admin_keyboard())
    
#     CHANNEL_STATE = None

# # Обработка контента для рассылки
# @bot.message_handler(content_types=['text', 'photo', 'video', 'animation', 'document', 'audio', 'voice'],
#                      func=lambda m: m.chat.id == ADMIN_ID and BROADCAST_STATE)
# def handle_broadcast_content(message):
#     global BROADCAST_STATE, BROADCAST_MESSAGES
#     msg_text = message.text or message.caption

#     if msg_text == "❌ Отмена":
#         BROADCAST_STATE = False
#         BROADCAST_MESSAGES = []
#         bot.reply_to(message, "Отменено.", reply_markup=get_admin_keyboard())
#         return

#     if msg_text == "▶️ Отправить всем":
#         BROADCAST_STATE = False
#         if not BROADCAST_MESSAGES:
#             bot.reply_to(message, "Пусто. Отмена.", reply_markup=get_admin_keyboard())
#             return

#         bot.reply_to(message, "Рассылаю...", reply_markup=get_admin_keyboard())
#         users = get_all_users()
#         success = 0
        
#         for u in users:
#             try:
#                 bot.copy_messages(u, ADMIN_ID, BROADCAST_MESSAGES)
#                 success += 1
#             except Exception:
#                 # Если сообщение не ушло, значит чат удален или бот в блоке
#                 remove_user(u)
                
#         BROADCAST_MESSAGES = []
#         bot.send_message(ADMIN_ID, f"Готово! Доставлено: {success}/{len(users)}")
#         return

#     BROADCAST_MESSAGES.append(message.message_id)

# --- АДМИНКА ---
BROADCAST_STATE = False
WAITING_FOR_COUNT = False
BROADCAST_MESSAGES = []
CHANNEL_STATE = None

def get_admin_keyboard():
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("📊 Статистика", "📢 Рассылка")
    markup.row("⚙️ Каналы")
    return markup

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "📊 Статистика")
@bot.message_handler(commands=['stat'])
def admin_stat(message):
    users = get_all_users()
    bot.reply_to(message, f"Пользователей: {len(users)}")

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "📢 Рассылка")
def start_broadcast(message):
    global BROADCAST_STATE, BROADCAST_MESSAGES, WAITING_FOR_COUNT, CHANNEL_STATE
    BROADCAST_STATE = True
    WAITING_FOR_COUNT = False
    BROADCAST_MESSAGES = []
    CHANNEL_STATE = None
    
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("▶️ Отправить всем", "🔢 Указать количество")
    markup.row("❌ Отмена")
    bot.reply_to(message, "Кидай контент, затем выбирай как отправить.", reply_markup=markup)

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "⚙️ Каналы")
def manage_channels_menu(message):
    global BROADCAST_STATE, WAITING_FOR_COUNT
    BROADCAST_STATE = False
    WAITING_FOR_COUNT = False
    
    channels = get_channels()
    text = "Рекламные каналы:\n" + ("\n".join(channels) if channels else "Пусто")
    
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("➕ Добавить канал", "➖ Удалить канал")
    markup.row("🔙 Назад")
    bot.reply_to(message, text, reply_markup=markup)

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text in ["➕ Добавить канал", "➖ Удалить канал"])
def channel_action_start(message):
    global CHANNEL_STATE
    if message.text == "➕ Добавить канал":
        CHANNEL_STATE = 'add'
        bot.reply_to(message, "Пришли юзернейм (например @mychannel).")
    else:
        CHANNEL_STATE = 'remove'
        bot.reply_to(message, "Пришли юзернейм для удаления.")

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and m.text == "🔙 Назад")
def back_to_main(message):
    global CHANNEL_STATE
    CHANNEL_STATE = None
    bot.reply_to(message, "Главное меню", reply_markup=get_admin_keyboard())

@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and CHANNEL_STATE in ['add', 'remove'])
def process_channel_input(message):
    global CHANNEL_STATE
    username = message.text.strip()
    
    if not username.startswith('@'):
        bot.reply_to(message, "Ошибка: юзернейм должен начинаться с @")
        return

    if CHANNEL_STATE == 'add':
        add_channel(username)
        bot.reply_to(message, f"Канал {username} добавлен!", reply_markup=get_admin_keyboard())
    else:
        remove_channel(username)
        bot.reply_to(message, f"Канал {username} удален!", reply_markup=get_admin_keyboard())
    
    CHANNEL_STATE = None

# Обработка ввода лимита пользователей
@bot.message_handler(func=lambda m: m.chat.id == ADMIN_ID and WAITING_FOR_COUNT)
def process_broadcast_count(message):
    global WAITING_FOR_COUNT, BROADCAST_MESSAGES

    if message.text == "❌ Отмена":
        WAITING_FOR_COUNT = False
        BROADCAST_MESSAGES = []
        bot.reply_to(message, "Отменено.", reply_markup=get_admin_keyboard())
        return

    if not message.text.isdigit():
        bot.reply_to(message, "Это не число. Введи цифрами.")
        return

    limit = int(message.text)
    WAITING_FOR_COUNT = False

    bot.reply_to(message, f"Рассылаю {limit} пользователям...", reply_markup=get_admin_keyboard())
    users = get_all_users()[:limit] # Обрезаем список базы данных
    success = 0
    
    for u in users:
        try:
            bot.copy_messages(u, ADMIN_ID, BROADCAST_MESSAGES)
            success += 1
        except:
            remove_user(u)
            
    BROADCAST_MESSAGES = []
    bot.send_message(ADMIN_ID, f"Готово! Доставлено: {success}/{len(users)}")

# Обработка контента для рассылки
@bot.message_handler(content_types=['text', 'photo', 'video', 'animation', 'document', 'audio', 'voice'],
                     func=lambda m: m.chat.id == ADMIN_ID and BROADCAST_STATE)
def handle_broadcast_content(message):
    global BROADCAST_STATE, BROADCAST_MESSAGES, WAITING_FOR_COUNT
    msg_text = message.text or message.caption

    if msg_text == "❌ Отмена":
        BROADCAST_STATE = False
        BROADCAST_MESSAGES = []
        bot.reply_to(message, "Отменено.", reply_markup=get_admin_keyboard())
        return

    # Если нажали "Указать количество"
    if msg_text == "🔢 Указать количество":
        if not BROADCAST_MESSAGES:
            bot.reply_to(message, "Пусто. Сначала добавь контент.", reply_markup=get_admin_keyboard())
            BROADCAST_STATE = False
            return
            
        BROADCAST_STATE = False
        WAITING_FOR_COUNT = True
        
        markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add("❌ Отмена")
        bot.reply_to(message, "Введи количество пользователей (числом):", reply_markup=markup)
        return

    # Если нажали "Отправить всем"
    if msg_text == "▶️ Отправить всем":
        BROADCAST_STATE = False
        if not BROADCAST_MESSAGES:
            bot.reply_to(message, "Пусто. Отмена.", reply_markup=get_admin_keyboard())
            return

        bot.reply_to(message, "Рассылаю всем...", reply_markup=get_admin_keyboard())
        users = get_all_users()
        success = 0
        
        for u in users:
            try:
                bot.copy_messages(u, ADMIN_ID, BROADCAST_MESSAGES)
                success += 1
            except:
                remove_user(u) # Удаляем заблокировавших
                
        BROADCAST_MESSAGES = []
        bot.send_message(ADMIN_ID, f"Готово! Доставлено: {success}/{len(users)}")
        return

    BROADCAST_MESSAGES.append(message.message_id)

# --- УТИЛИТЫ И ПАРСЕРЫ ---
def make_caption(title):
    if title and title.strip():
        return f"{title.strip()}\n\nСпасибо, что пользуетесь — {SIGNATURE}"
    return f"Спасибо, что пользуетесь — {SIGNATURE}"

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    if not validate_user(message): return
    markup = get_admin_keyboard() if message.chat.id == ADMIN_ID else None
    text = (
        "Добро пожаловать!\n\n"
        "Скиньте мне ссылку на пост из Instagram, Pinterest или TikTok, "
        "откуда нужно выгрузить медиа — через пару секунд всё будет у вас!\n\n"
        "Поддерживаю фото, видео и карусели."
    )
    bot.send_message(message.chat.id, text, reply_markup=markup)
    
    # bot.send_message(message.chat.id, "Скинь ссылку (TikTok, Pinterest, Inst).", reply_markup=markup)

@bot.message_handler(func=lambda message: 'tiktok.com' in message.text)
def download_tiktok(message):
    if not validate_user(message): return
    bot.reply_to(message, "Качаю из TikTok...")
    try:
        response = requests.post("https://www.tikwm.com/api/", data={'url': message.text}).json()
        if response.get('code') == 0:
            data = response['data']
            caption_text = make_caption(data.get('title', ''))
            if 'images' in data:
                media_group = [telebot.types.InputMediaPhoto(img) for img in data['images'][:10]]
                if media_group: media_group[0].caption = caption_text
                bot.send_media_group(message.chat.id, media_group)
            else:
                bot.send_video(message.chat.id, data.get('play'), caption=caption_text)
        else:
            bot.reply_to(message, "Не вышло.")
    except Exception as e:
        bot.reply_to(message, "Сбой.")
        print(e)

@bot.message_handler(func=lambda message: 'pinterest.com' in message.text or 'pin.it' in message.text)
def download_pinterest(message):
    if not validate_user(message): return
    bot.reply_to(message, "Качаю из Pinterest...")
    try:
        ydl_opts = {'outtmpl': 'pin_%(id)s.%(ext)s'}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(message.text, download=True)
            filename = ydl.prepare_filename(info)
            caption_text = make_caption(info.get('title', ''))
        with open(filename, 'rb') as f:
            bot.send_video(message.chat.id, f, caption=caption_text)
        os.remove(filename)
    except:
        try:
            result = subprocess.run(['gallery-dl', '-g', message.text], capture_output=True, text=True)
            if not result.stdout:
                bot.reply_to(message, "Медиа не найдено.")
                return
            images = list(dict.fromkeys([link for link in result.stdout.strip().split('\n') if link.startswith('http')]))
            caption_text = make_caption("")
            if len(images) == 1:
                bot.send_photo(message.chat.id, images[0], caption=caption_text)
            elif len(images) > 1:
                media_group = [telebot.types.InputMediaPhoto(img) for img in images[:10]]
                media_group[0].caption = caption_text
                bot.send_media_group(message.chat.id, media_group)
        except Exception as e:
            bot.reply_to(message, "Сбой.")
            print(e)

@bot.message_handler(func=lambda message: 'instagram.com' in message.text)
def download_instagram(message):
    if not validate_user(message): return
    bot.reply_to(message, "Качаю из Instagram...")
    cookie_path = 'cookies.txt'
    try:
        ydl_opts = {'outtmpl': 'insta_%(id)s.%(ext)s', 'cookiefile': cookie_path}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(message.text, download=True)
            filename = ydl.prepare_filename(info)
            caption_text = make_caption(info.get('title', ''))
        with open(filename, 'rb') as f:
            bot.send_video(message.chat.id, f, caption=caption_text)
        os.remove(filename)
    except:
        try:
            result = subprocess.run(['gallery-dl', '--cookies', cookie_path, '-g', message.text], capture_output=True, text=True)
            if not result.stdout:
                bot.reply_to(message, "Не вышло.")
                return
            images = list(dict.fromkeys([link for link in result.stdout.strip().split('\n') if link.startswith('http')]))
            caption_text = make_caption("")
            if len(images) == 1:
                bot.send_photo(message.chat.id, images[0], caption=caption_text)
            elif len(images) > 1:
                media_group = [telebot.types.InputMediaPhoto(img) for img in images[:10]]
                media_group[0].caption = caption_text
                bot.send_media_group(message.chat.id, media_group)
        except Exception as e:
            bot.reply_to(message, "Сбой.")
            print(e)

# --- НАСТРОЙКА ВЕБХУКОВ ---
# Сюда Телеграм будет присылать сообщения
@app.route('/' + TOKEN, methods=['POST'])
def get_message():
    json_string = request.get_data().decode('utf-8')
    update = telebot.types.Update.de_json(json_string)
    bot.process_new_updates([update])
    return "!", 200

# Страница-заглушка для установки вебхука
@app.route('/')
def webhook_setup():
    bot.remove_webhook()
    # Говорим Телеграму, куда слать данные
    bot.set_webhook(url=APP_URL + TOKEN)
    return "Вебхук успешно установлен! Бот готов к работе.", 200

if __name__ == '__main__':
    # Хостинги вроде Railway сами задают порт через переменные окружения
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)