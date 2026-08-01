#!/usr/bin/env python3
import os
import json
import random
import re
from datetime import datetime
import telebot
from telebot import types

# Define local DB file matching Node.js
DB_FILE = 'db.json'
DEFAULT_TOKEN = '8679832165:AAH9SWUtyAXyGMkhpCpJfDsnjsL0hvMlThk'
TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', DEFAULT_TOKEN)

# Initialize bot
bot = telebot.TeleBot(TOKEN)

# In-memory registration and transaction wizard sessions
sessions = {}

# Load local JSON database
def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, 'r', encoding='utf-8') as f:
                parsed = json.load(f)
                settings = parsed.get('settings', {})
                settings['adminSecretCode'] = '575244'
                return {
                    'users': parsed.get('users', []),
                    'transactions': parsed.get('transactions', []),
                    'settings': settings,
                    'emailLogs': parsed.get('emailLogs', [])
                }
        except Exception as e:
            print(f"Error loading DB: {e}. Resetting...")
    
    default_db = {
        'users': [],
        'transactions': [],
        'settings': {
            'adminTelegramId': None,
            'adminSecretCode': '575244'
        },
        'emailLogs': []
    }
    save_db(default_db)
    return default_db

# Save database
def save_db(data):
    try:
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Error saving DB: {e}")

# Helpers to get and find entities
def get_user_by_tg_id(db, tg_id):
    for u in db['users']:
        if u['telegramId'] == tg_id:
            return u
    return None

def get_user_by_username(db, username):
    clean = username.strip().lower()
    for u in db['users']:
        if u['username'].strip().lower() == clean:
            return u
    return None

def get_user_by_email(db, email):
    clean = email.strip().lower()
    for u in db['users']:
        if u['email'].strip().lower() == clean:
            return u
    return None

def get_user_by_ref_code(db, code):
    for u in db['users']:
        if u['referralCode'] == code:
            return u
    return None

def get_txn_by_id(db, tx_id):
    for t in db['transactions']:
        if str(t['id']) == str(tx_id):
            return t
    return None

def auto_register_admin(db, tg_id):
    settings = db.get('settings', {})
    if settings.get('adminTelegramId') == tg_id:
        user = get_user_by_tg_id(db, tg_id)
        if not user:
            new_user = {
                'id': str(tg_id),
                'telegramId': tg_id,
                'username': 'SystemAdmin',
                'email': 'admin@forosbank.com',
                'password': str(random.randint(100000, 999999)),
                'balance': 1000000.0,
                'referralCode': f"ADMIN_{tg_id}",
                'referredBy': None,
                'registeredAt': datetime.utcnow().isoformat() + 'Z',
                'status': 'verified'
            }
            db['users'].append(new_user)
            save_db(db)
            print(f"[Admin Account Auto-Created] Created high-privilege account for admin {tg_id}")
            return new_user
        return user
    return None

# --- Main Keyboards ---
def get_main_keyboard(tg_id=None, db=None):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    b1 = types.KeyboardButton('💰 Balance')
    b2 = types.KeyboardButton('💳 Add Money / Payment')
    b3 = types.KeyboardButton('📥 Add/Withdraw Section')
    b4 = types.KeyboardButton('📋 Orders / Withdrawals')
    
    is_admin = False
    if tg_id is not None and db is not None:
        if db.get('settings', {}).get('adminTelegramId') == tg_id:
            is_admin = True
            
    if is_admin:
        b5 = types.KeyboardButton('⚙️ Admin Controls')
        b6 = types.KeyboardButton('📧 Email Ledger')
        b7 = types.KeyboardButton('📋 Menu')
        markup.add(b1, b2, b3, b4, b5, b6, b7)
    else:
        b5 = types.KeyboardButton('📋 Menu')
        markup.add(b1, b2, b3, b4, b5)
    return markup

# Welcome and start registration
@bot.message_handler(commands=['start'])
def command_start(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    
    # Check for admin start deep-linking parameter
    parts = message.text.split()
    if len(parts) > 1 and parts[1].startswith('setadmin_'):
        code = parts[1].replace('setadmin_', '').strip()
        settings = db.get('settings', {})
        if code == settings.get('adminSecretCode'):
            db['settings']['adminTelegramId'] = tg_id
            db['settings']['adminSecretCode'] = '575244'
            save_db(db)
            auto_register_admin(db, tg_id)
            bot.send_message(
                chat_id,
                "🎉 **Success!** You are now registered as the **FOROS BANK Admin**.\n\nYou will receive real-time notifications for deposits and withdrawals and can approve or reject them directly inside this chat!",
                parse_mode='Markdown',
                reply_markup=get_main_keyboard(tg_id, db)
            )
            return
        else:
            bot.send_message(chat_id, "❌ **Incorrect Security Code.** Please copy the active code from the Web Dashboard and try again.")
            return

    # Trigger admin auto registration if they are already defined as admin in DB
    is_admin = db.get('settings', {}).get('adminTelegramId') == tg_id
    if is_admin:
        auto_register_admin(db, tg_id)

    user = get_user_by_tg_id(db, tg_id)
    if user:
        bot.send_message(
            chat_id,
            f"🏦 **Welcome back to personal FOROS BANK**\n\nYour account is fully verified.\n\n💰 Balance: **{user['balance']:.2f} BDT**\n\nChoose an option from the menu to continue:",
            parse_mode='Markdown',
            reply_markup=get_main_keyboard(tg_id, db)
        )
        return

    # Check for referral parameter
    referred_by = None
    if len(parts) > 1 and parts[1].startswith('REF_'):
        referred_by = parts[1]

    # Initialize new registration session
    sessions[tg_id] = {
        'state': 'AWAITING_USERNAME',
        'referredBy': referred_by
    }

    bot.send_message(
        chat_id,
        "💰 **Welcome to personal FOROS BANK**\n\n🎁 **Welcome bonus: 5 BDT**",
        parse_mode='Markdown'
    )
    bot.send_message(
        chat_id,
        "To start banking and access deposits, withdrawals, and your dashboard, please complete your registration.\n\n👤 **Step 1 of 3**\nPlease enter your desired **Username**:"
    )

# Set admin telegram ID
@bot.message_handler(commands=['setadmin'])
def command_set_admin(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()

    parts = message.text.split()
    if len(parts) < 2:
        bot.send_message(chat_id, "❌ Please provide the security code. Usage: `/setadmin <code>`", parse_mode='Markdown')
        return

    code = parts[1].strip()
    settings = db['settings']

    if code == settings['adminSecretCode']:
        db['settings']['adminTelegramId'] = tg_id
        # Keep code permanent
        db['settings']['adminSecretCode'] = '575244'
        save_db(db)
        auto_register_admin(db, tg_id)
        bot.send_message(
            chat_id,
            "🎉 **Success!** You are now registered as the **FOROS BANK Admin**.\n\nYou will receive real-time notifications for deposits and withdrawals and can approve or reject them directly inside this chat!",
            parse_mode='Markdown',
            reply_markup=get_main_keyboard(tg_id, db)
        )
    else:
        bot.send_message(chat_id, "❌ **Incorrect Security Code.** Please copy the active code from the Web Dashboard and try again.")

# --- Admin Command Handlers ---
@bot.message_handler(commands=['admin'])
def command_admin(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_admin_portal(chat_id)

@bot.message_handler(func=lambda msg: msg.text == '⚙️ Admin Controls')
def text_admin_controls(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_admin_portal(chat_id)

@bot.message_handler(commands=['setbalance'])
def command_set_balance(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    handle_set_balance_command(chat_id, message.text)

@bot.message_handler(commands=['userinfo'])
def command_user_info(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    handle_user_info_command(chat_id, message.text)

@bot.message_handler(commands=['users'])
def command_users(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_user_directory_to_admin(chat_id)

@bot.message_handler(commands=['pending'])
def command_pending(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_pending_approvals_to_admin(chat_id)

@bot.message_handler(commands=['sysinfo'])
def command_sysinfo(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_system_analytics_to_admin(chat_id)

@bot.message_handler(commands=['ledger', 'emails'])
def command_ledger(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_email_ledger_to_admin(chat_id)

@bot.message_handler(func=lambda msg: msg.text == '📧 Email Ledger')
def text_email_ledger(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()
    if db.get('settings', {}).get('adminTelegramId') != tg_id:
        bot.send_message(chat_id, "❌ Unauthorized admin command.")
        return
    send_email_ledger_to_admin(chat_id)

# Check balance command
@bot.message_handler(func=lambda msg: msg.text == '💰 Balance' or msg.text == '/balance')
def handle_balance(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()

    user = get_user_by_tg_id(db, tg_id)
    if not user:
        bot.send_message(chat_id, "Please use /start to register first!")
        return

    bot.send_message(
        chat_id,
        f"💰 **FOROS BANK Balance Inquiry**\n\n👤 **Username:** {user['username']}\n📧 **Email:** {user['email']}\n🏦 **Balance:** **{user['balance']:.2f} BDT**\n\n🔗 **Your Referral Link:**\n`https://t.me/ForosBankBot?start={user['referralCode']}`\n(Share and earn **+2.00 BDT** per registration!)",
        parse_mode='Markdown'
    )

# Show payment info
@bot.message_handler(func=lambda msg: msg.text == '💳 Add Money / Payment' or msg.text == '/payment')
def handle_payment(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()

    user = get_user_by_tg_id(db, tg_id)
    if not user:
        bot.send_message(chat_id, "Please use /start to register first!")
        return

    send_payment_options(chat_id)

def send_payment_options(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton('📱 bKash', callback_data='dep_method_bKash')
    b2 = types.InlineKeyboardButton('📱 Nagad', callback_data='dep_method_Nagad')
    b3 = types.InlineKeyboardButton('📱 Rocket', callback_data='dep_method_Rocket')
    b4 = types.InlineKeyboardButton('🏦 Bank/Card', callback_data='dep_method_Bank')
    markup.add(b1, b2, b3, b4)
    bot.send_message(
        chat_id,
        "💳 **FOROS BANK Deposit Channels**\n\nSelect a payment gateway below to see transfer instructions:",
        reply_markup=markup
    )

# Add or Withdraw section menu
@bot.message_handler(func=lambda msg: msg.text == '📥 Add/Withdraw Section' or msg.text == '/add_withdraw')
def handle_add_withdraw(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()

    user = get_user_by_tg_id(db, tg_id)
    if not user:
        bot.send_message(chat_id, "Please use /start to register first!")
        return

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton('➕ Add Money (Deposit)', callback_data='action_deposit')
    b2 = types.InlineKeyboardButton('➖ Withdraw Money', callback_data='action_withdraw')
    markup.add(b1, b2)
    bot.send_message(chat_id, "📥 **FOROS BANK - Add/Withdraw Section**\n\nSelect an operation below:", reply_markup=markup)

# Show order status
@bot.message_handler(func=lambda msg: msg.text == '📋 Orders / Withdrawals' or msg.text == '/order')
def handle_orders(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    db = load_db()

    user = get_user_by_tg_id(db, tg_id)
    if not user:
        bot.send_message(chat_id, "Please use /start to register first!")
        return

    all_tx = [t for t in db['transactions'] if t['telegramId'] == tg_id]
    if not all_tx:
        bot.send_message(chat_id, f"📋 **Your Transaction Orders**\n\nNo orders found for registered Gmail: **{user['email']}**")
        return

    list_text = f"📋 **Orders for: {user['email']}**\n\n"
    for tx in reversed(all_tx[-8:]):
        status_emoji = '✅' if tx['status'] == 'approved' else '❌' if tx['status'] == 'rejected' else '⏳'
        type_lbl = '📥 Add' if tx['type'] == 'deposit' else '📤 Withdraw'
        detail = f"TxId: {tx['transactionId']}" if tx['type'] == 'deposit' else f"To: {tx['accountNumber']}"
        list_text += f"{status_emoji} **#{tx['id']}** [{type_lbl}] **{tx['amount']:.2f} BDT**\nMethod: {tx['method']} | {detail}\nStatus: _{tx['status'].upper()}_\n\n"

    bot.send_message(chat_id, list_text, parse_mode='Markdown')

# Standard menu
@bot.message_handler(func=lambda msg: msg.text == '📋 Menu' or msg.text == '/menu')
def handle_menu(message):
    tg_id = message.from_user.id
    db = load_db()
    bot.send_message(
        message.chat.id,
        "🏦 **FOROS BANK main keyboard loaded**",
        reply_markup=get_main_keyboard(tg_id, db)
    )

# Conversation handling
@bot.message_handler(func=lambda msg: True)
def handle_all_messages(message):
    tg_id = message.from_user.id
    chat_id = message.chat.id
    text = message.text.strip()
    db = load_db()

    session = sessions.get(tg_id)
    if not session:
        bot.send_message(chat_id, "Please type /start to access the FOROS BANK bot.")
        return

    state = session.get('state')

    # REGISTRATION: Step 1 (Username)
    if state == 'AWAITING_USERNAME':
        clean_user = re.sub(r'[^a-zA-Z0-9_]', '', text)
        if len(clean_user) < 3:
            bot.send_message(chat_id, "❌ Username must be at least 3 alphanumeric characters. Please try again:")
            return
        sessions[tg_id]['tempUsername'] = clean_user
        sessions[tg_id]['state'] = 'AWAITING_EMAIL'
        bot.send_message(chat_id, "📧 **Step 2 of 3**\nPlease enter your **Gmail address** (receipts will be sent here):")

    # REGISTRATION: Step 2 (Email)
    elif state == 'AWAITING_EMAIL':
        email = text.lower()
        if not re.match(r'^[^\s@]+@gmail\.com$', email):
            bot.send_message(chat_id, "❌ Please provide a valid **Gmail** address ending with @gmail.com:")
            return
        
        if get_user_by_email(db, email):
            bot.send_message(chat_id, "❌ This Gmail is already registered. Please provide a different Gmail address:")
            return

        sessions[tg_id]['tempEmail'] = email
        sessions[tg_id]['state'] = 'AWAITING_PASSWORD'
        bot.send_message(chat_id, "🔒 **Step 3 of 3**\nEnter a secure **Password** to complete registration (any random password is fine):")

    # REGISTRATION: Step 3 (Password)
    elif state == 'AWAITING_PASSWORD':
        password = text
        if len(password) < 4:
            bot.send_message(chat_id, "❌ Password should be at least 4 characters. Try again:")
            return

        temp_user = session.get('tempUsername')
        temp_email = session.get('tempEmail')
        ref_code = f"REF_{random.randint(100000, 999999)}"
        referred_by = session.get('referredBy')

        new_user = {
            'id': str(tg_id),
            'telegramId': tg_id,
            'username': temp_user,
            'email': temp_email,
            'password': password,
            'balance': 5.0, # Welcome bonus: 5 BDT
            'referralCode': ref_code,
            'referredBy': referred_by,
            'registeredAt': datetime.utcnow().isoformat() + 'Z',
            'status': 'verified'
        }

        # Handle Referral Bonus
        if referred_by:
            referrer = get_user_by_ref_code(db, referred_by)
            if referrer:
                referrer['balance'] = round(referrer['balance'] + 2.0, 2)
                new_user['balance'] = round(new_user['balance'] + 1.0, 2)
                try:
                    bot.send_message(
                        referrer['telegramId'],
                        f"🎉 **Referral Success!**\n\nUser @{temp_user} registered using your referral code. You received **+2.00 BDT** bonus!"
                    )
                except Exception:
                    pass

        db['users'].append(new_user)
        save_db(db)

        bal_str = '6.00 BDT' if referred_by else '5.00 BDT'
        bot.send_message(
            chat_id,
            f"🎉 **Registration Completed Successfully!**\n\nYour account has been fully verified and activated.\n\n💰 **Current Balance:** {bal_str}\n🎁 Welcome bonus has been credited.\n\n🔗 **Your Referral Link:**\nhttps://t.me/ForosBankBot?start={ref_code}\n(Share and earn BDT 2!)",
            parse_mode='Markdown',
            reply_markup=get_main_keyboard(tg_id, db)
        )
        sessions.pop(tg_id, None)

    # FINANCE: Deposit Amount
    elif state == 'AWAITING_DEPOSIT_AMOUNT':
        try:
            amount = float(text)
            if amount <= 0:
                raise ValueError()
        except ValueError:
            bot.send_message(chat_id, "❌ Invalid amount. Please enter a valid number of BDT (e.g. 500):")
            return

        sessions[tg_id]['tempAmount'] = amount
        sessions[tg_id]['state'] = 'AWAITING_DEPOSIT_TXNID'
        bot.send_message(
            chat_id, 
            f"📝 **Payment gateway:** {session['tempMethod']}\n💰 **Amount:** {amount} BDT\n\nPlease submit the **Transaction ID (TxnID)** of your payment to verify this deposit:"
        )

    # FINANCE: Deposit Transaction ID
    elif state == 'AWAITING_DEPOSIT_TXNID':
        txn_id = text
        if len(txn_id) < 5:
            bot.send_message(chat_id, "❌ Invalid Transaction ID. Please enter a valid TxnID:")
            return

        user = get_user_by_tg_id(db, tg_id)
        method = session['tempMethod']
        amount = session['tempAmount']
        gateway_no = '2305072372001' if method == 'Bank' else '01625174905'

        new_tx = {
            'id': str(random.randint(100000, 999999)),
            'telegramId': tg_id,
            'username': user['username'],
            'email': user['email'],
            'type': 'deposit',
            'method': method,
            'amount': amount,
            'accountNumber': gateway_no,
            'transactionId': txn_id,
            'status': 'pending',
            'createdAt': datetime.utcnow().isoformat() + 'Z',
            'updatedAt': datetime.utcnow().isoformat() + 'Z'
        }

        db['transactions'].append(new_tx)
        save_db(db)

        bot.send_message(
            chat_id,
            f"⏳ **Deposit Request Received!**\n\n💵 **Amount:** {amount} BDT\n💳 **Gateway:** {method}\n📝 **Txn ID:** {txn_id}\n🆔 **Order ID:** #{new_tx['id']}\n\nYour transaction is sent for manual verification.",
            reply_markup=get_main_keyboard()
        )

        notify_admin_of_tx(db, new_tx)
        sessions.pop(tg_id, None)

    # FINANCE: Withdrawal Account
    elif state == 'AWAITING_WITHDRAW_ACCOUNT':
        if len(text) < 8:
            bot.send_message(chat_id, "❌ Invalid account. Please enter a complete and correct account or phone number:")
            return

        sessions[tg_id]['tempAccountNo'] = text
        sessions[tg_id]['state'] = 'AWAITING_WITHDRAW_AMOUNT'
        user = get_user_by_tg_id(db, tg_id)
        bot.send_message(
            chat_id,
            f"💳 **Method:** {session['tempMethod']}\n📱 **Recipient Account:** {text}\n💰 **Your Balance:** {user['balance']:.2f} BDT\n\nEnter the amount in BDT you wish to withdraw:"
        )

    # FINANCE: Withdrawal Amount
    elif state == 'AWAITING_WITHDRAW_AMOUNT':
        try:
            amount = float(text)
            if amount <= 0:
                raise ValueError()
        except ValueError:
            bot.send_message(chat_id, "❌ Invalid amount. Please enter a valid number of BDT:")
            return

        user = get_user_by_tg_id(db, tg_id)
        if amount > user['balance']:
            bot.send_message(chat_id, f"❌ **Insufficient Balance!**\n\nYour current balance is **{user['balance']:.2f} BDT**.\n\nPlease enter a smaller amount:")
            return

        method = session['tempMethod']
        account_no = session['tempAccountNo']

        # Hold balance immediately
        for u in db['users']:
            if u['telegramId'] == tg_id:
                u['balance'] = round(u['balance'] - amount, 2)
                break

        new_tx = {
            'id': str(random.randint(100000, 999999)),
            'telegramId': tg_id,
            'username': user['username'],
            'email': user['email'],
            'type': 'withdrawal',
            'method': method,
            'amount': amount,
            'accountNumber': account_no,
            'transactionId': None,
            'status': 'pending',
            'createdAt': datetime.utcnow().isoformat() + 'Z',
            'updatedAt': datetime.utcnow().isoformat() + 'Z'
        }

        db['transactions'].append(new_tx)
        save_db(db)

        bot.send_message(
            chat_id,
            f"⏳ **Withdrawal Request Submitted!**\n\n💵 **Amount:** {amount} BDT\n💳 **Method:** {method}\n📱 **To Account:** {account_no}\n🆔 **Order ID:** #{new_tx['id']}\n\nReserving BDT from balance. Admin has been notified.",
            reply_markup=get_main_keyboard()
        )

        notify_admin_of_tx(db, new_tx)
        sessions.pop(tg_id, None)

# Notify admin using inline keyboard
def notify_admin_of_tx(db, tx):
    admin_id = db['settings'].get('adminTelegramId')
    if not admin_id:
        print("Admin has not registered their Telegram ID yet.")
        return

    type_lbl = '📥 DEPOSIT APPROVAL' if tx['type'] == 'deposit' else '📤 WITHDRAWAL APPROVAL'
    acc_lbl = 'Sent To Gateway' if tx['type'] == 'deposit' else 'Recipient Account'
    extra = f"Txn ID: *{tx['transactionId']}*" if tx['type'] == 'deposit' else ''

    message = (
        f"🔔 **NEW ACTION REQUEST: {type_lbl}**\n\n"
        f"🆔 **Order ID:** #{tx['id']}\n"
        f"👤 **User:** {tx['username']} ({tx['email']})\n"
        f"💳 **Gateway:** {tx['method']}\n"
        f"💵 **Amount:** *{tx['amount']:.2f} BDT*\n"
        f"📱 **{acc_lbl}:** `{tx['accountNumber']}`\n"
        f"{extra}\n"
        f"Please verify and approve or reject using the buttons below:"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton('Approve ✅', callback_data=f"adm_app_{tx['id']}")
    b2 = types.InlineKeyboardButton('Reject ❌', callback_data=f"adm_rej_{tx['id']}")
    markup.add(b1, b2)

    try:
        bot.send_message(admin_id, message, parse_mode='Markdown', reply_markup=markup)
    except Exception as e:
        print(f"Failed to notify admin in Telegram: {e}")

# Inline query feedback (Approve / Reject)
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    data = call.data
    tg_id = call.from_user.id
    chat_id = call.message.chat.id
    db = load_db()

    # User finance selections
    if data == 'action_deposit':
        bot.answer_callback_query(call.id)
        send_payment_options(chat_id)
        return

    if data == 'action_withdraw':
        bot.answer_callback_query(call.id)
        markup = types.InlineKeyboardMarkup(row_width=2)
        b1 = types.InlineKeyboardButton('bKash', callback_data='wth_method_bKash')
        b2 = types.InlineKeyboardButton('Nagad', callback_data='wth_method_Nagad')
        b3 = types.InlineKeyboardButton('Rocket', callback_data='wth_method_Rocket')
        b4 = types.InlineKeyboardButton('Bank/Card', callback_data='wth_method_Bank')
        markup.add(b1, b2, b3, b4)
        bot.send_message(chat_id, "➖ **Money Withdrawal Request**\n\nSelect the payment channel you want to receive funds on:", reply_markup=markup)
        return

    if data.startswith('dep_method_'):
        method = data.replace('dep_method_', '')
        bot.answer_callback_query(call.id)
        sessions[tg_id] = {
            'state': 'AWAITING_DEPOSIT_AMOUNT',
            'tempMethod': method
        }
        num_txt = 'Bank Account Number: *2305072372001*' if method == 'Bank' else f"Phone Number: *01625174905*"
        bot.send_message(chat_id, f"💰 **Add Money via {method}**\n\nSend money to details below:\n\nℹ️ Payment Detail: {num_txt}\n\n👉 Enter the **amount** you deposited in BDT:", parse_mode='Markdown')
        return

    if data.startswith('wth_method_'):
        method = data.replace('wth_method_', '')
        bot.answer_callback_query(call.id)
        sessions[tg_id] = {
            'state': 'AWAITING_WITHDRAW_ACCOUNT',
            'tempMethod': method
        }
        lbl = 'Bank Account Number & Name' if method == 'Bank' else f"{method} Mobile Number"
        bot.send_message(chat_id, f"➖ **Withdrawal via {method}**\n\nEnter the recipient **{lbl}**:")
        return

    # Admin actions
    if data.startswith('admin_view_'):
        is_admin = db.get('settings', {}).get('adminTelegramId') == tg_id
        if not is_admin:
            bot.answer_callback_query(call.id, text="Unauthorized admin request.")
            return

        if data == 'admin_view_pending':
            send_pending_approvals_to_admin(chat_id)
        elif data == 'admin_view_users':
            send_user_directory_to_admin(chat_id)
        elif data == 'admin_view_emails':
            send_email_ledger_to_admin(chat_id)
        elif data == 'admin_view_sysinfo':
            send_system_analytics_to_admin(chat_id)

        bot.answer_callback_query(call.id)
        return

    # Admin approval/rejection actions
    if data.startswith('adm_app_') or data.startswith('adm_rej_') or data.startswith('admin_approve_') or data.startswith('admin_reject_'):
        admin_id = db['settings'].get('adminTelegramId')
        if tg_id != admin_id:
            bot.answer_callback_query(call.id, "Unauthorized: You are not the registered admin.")
            return

        is_approve = data.startswith('adm_app_') or data.startswith('admin_approve_')
        tx_id = data.replace('adm_app_', '').replace('admin_approve_', '') if is_approve else data.replace('adm_rej_', '').replace('admin_reject_', '')
        tx = get_txn_by_id(db, tx_id)

        if not tx:
            bot.answer_callback_query(call.id, "Transaction not found.")
            return

        if tx['status'] != 'pending':
            bot.answer_callback_query(call.id, "Already processed.")
            bot.edit_message_text(f"⚠️ **Transaction #{tx_id} already processed.** Status: {tx['status'].upper()}", chat_id, call.message.message_id)
            return

        if is_approve:
            tx['status'] = 'approved'
            if tx['type'] == 'deposit':
                for u in db['users']:
                    if u['telegramId'] == tx['telegramId']:
                        u['balance'] = round(u['balance'] + tx['amount'], 2)
                        break
            
            bot.answer_callback_query(call.id, "Transaction Approved.")
            bot.edit_message_text(f"✅ **Approved Successfully**\n\nOrder ID: #{tx['id']}\nUser: {tx['username']}\nAmount: {tx['amount']} BDT", chat_id, call.message.message_id)
            
            # Notify User
            try:
                user_bal = 0
                for u in db['users']:
                    if u['telegramId'] == tx['telegramId']:
                        user_bal = u['balance']
                        break
                user_msg = (
                    f"✅ **Deposit Approved!**\n\nYour deposit of **{tx['amount']:.2f} BDT** was approved.\n💰 Current Balance: **{user_bal:.2f} BDT**"
                    if tx['type'] == 'deposit' else
                    f"✅ **Withdrawal Completed!**\n\nYour withdrawal request for **{tx['amount']:.2f} BDT** has been processed by the admin."
                )
                bot.send_message(tx['telegramId'], user_msg, parse_mode='Markdown')
            except Exception:
                pass
        else:
            tx['status'] = 'rejected'
            if tx['type'] == 'withdrawal':
                # Refund balance held
                for u in db['users']:
                    if u['telegramId'] == tx['telegramId']:
                        u['balance'] = round(u['balance'] + tx['amount'], 2)
                        break

            bot.answer_callback_query(call.id, "Transaction Rejected.")
            bot.edit_message_text(f"❌ **Rejected / Cancelled**\n\nOrder ID: #{tx['id']}\nUser: {tx['username']}\nAmount: {tx['amount']} BDT", chat_id, call.message.message_id)
            
            # Notify User
            try:
                user_bal = 0
                for u in db['users']:
                    if u['telegramId'] == tx['telegramId']:
                        user_bal = u['balance']
                        break
                user_msg = (
                    f"❌ **Deposit Rejected**\n\nYour deposit request of **{tx['amount']:.2f} BDT** (TxID: {tx['transactionId']}) was rejected."
                    if tx['type'] == 'deposit' else
                    f"❌ **Withdrawal Rejected**\n\nYour withdrawal request was rejected. Locked funds refunded.\n💰 Current Balance: **{user_bal:.2f} BDT**"
                )
                bot.send_message(tx['telegramId'], user_msg, parse_mode='Markdown')
            except Exception:
                pass

        tx['updatedAt'] = datetime.utcnow().isoformat() + 'Z'
        save_db(db)

# --- Admin Navigation Helper Actions ---

# Send main Admin Control Dashboard Panel
def send_admin_portal(chat_id):
    db = load_db()
    text = (
        f"🛠️ **FOROS BANK - ADMINISTRATIVE PORTAL** 🛠️\n\n"
        f"As a verified system administrator, you have full administrative permission over user accounts, transactions, balances, and system logs.\n\n"
        f"**Command Reference:**\n"
        f"✍️ `/setbalance <username> <amount>` - Change user balance instantly (e.g. `/setbalance demo_user 1500`)\n"
        f"🔍 `/userinfo <username>` - Query deep user registration, balance, and transaction history.\n\n"
        f"**Quick Administrative Navigation:**"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    b1 = types.InlineKeyboardButton('⏳ Pending Approvals', callback_data='admin_view_pending')
    b2 = types.InlineKeyboardButton('👥 User Directory', callback_data='admin_view_users')
    b3 = types.InlineKeyboardButton('📧 Email Alerts Ledger', callback_data='admin_view_emails')
    b4 = types.InlineKeyboardButton('📊 System Analytics', callback_data='admin_view_sysinfo')
    markup.add(b1, b2, b3, b4)

    bot.send_message(chat_id, text, parse_mode='Markdown', reply_markup=markup)

# Show pending approval transactions
def send_pending_approvals_to_admin(chat_id):
    db = load_db()
    txs = [t for t in db['transactions'] if t['status'] == 'pending']
    if len(txs) == 0:
        bot.send_message(chat_id, "⏳ **Pending Approvals Queue**\n\nThere are currently no pending deposits or withdrawals in the verification queue!")
        return

    bot.send_message(chat_id, f"⏳ **Pending Approvals Queue ({len(txs)} item(s))**\n\nSelect a transaction below to approve or reject:")

    for tx in txs:
        type_label = '➕ DEPOSIT' if tx['type'] == 'deposit' else '➖ WITHDRAWAL'
        detail = f"TxnID: {tx['transactionId']}" if tx['type'] == 'deposit' else f"To Account: {tx['accountNumber']}"

        text = (
            f"🔹 **Order #{tx['id']}** ({type_label})\n"
            f"👤 **User:** {tx['username']} ({tx['email']})\n"
            f"💰 **Amount:** {tx['amount']} BDT\n"
            f"💳 **Method:** {tx['method']}\n"
            f"📝 **{detail}**\n"
            f"📅 **Submitted:** {tx.get('createdAt', '')}"
        )

        markup = types.InlineKeyboardMarkup(row_width=2)
        b1 = types.InlineKeyboardButton('✅ Approve', callback_data=f"admin_approve_{tx['id']}")
        b2 = types.InlineKeyboardButton('❌ Reject', callback_data=f"admin_reject_{tx['id']}")
        markup.add(b1, b2)

        bot.send_message(chat_id, text, parse_mode='Markdown', reply_markup=markup)

# Show complete list of registered users
def send_user_directory_to_admin(chat_id):
    db = load_db()
    users = db['users']
    if len(users) == 0:
        bot.send_message(chat_id, "👥 **User Directory**\n\nNo users registered yet.")
        return

    text = f"👥 **FOROS BANK User Directory ({len(users)} users)**\n\n"
    for i, u in enumerate(users):
        is_sys_admin = ' ⭐ [Admin]' if u['telegramId'] == db['settings'].get('adminTelegramId') else ''
        text += (
            f"{i + 1}. **{u['username']}** (ID: `{u['telegramId']}`){is_sys_admin}\n"
            f"   📧 {u['email']}\n"
            f"   💰 Balance: **{u['balance']:.2f} BDT**\n\n"
        )

    if len(text) > 4000:
        text = text[:3900] + '\n\n... [List truncated due to length limits]'

    bot.send_message(chat_id, text, parse_mode='Markdown')

# Show total system statistics and configurations
def send_system_analytics_to_admin(chat_id):
    db = load_db()
    users = db['users']
    txs = db['transactions']
    emails = db.get('emailLogs', [])

    total_deposits = sum(t['amount'] for t in txs if t['type'] == 'deposit' and t['status'] == 'approved')
    count_deposits = len([t for t in txs if t['type'] == 'deposit' and t['status'] == 'approved'])

    total_withdrawals = sum(t['amount'] for t in txs if t['type'] == 'withdrawal' and t['status'] == 'approved')
    count_withdrawals = len([t for t in txs if t['type'] == 'withdrawal' and t['status'] == 'approved'])

    pending_count = len([t for t in txs if t['status'] == 'pending'])

    text = (
        f"📊 **FOROS BANK SYSTEM ANALYTICS** 📊\n\n"
        f"👥 **Total Users:** {len(users)} registered\n"
        f"⏳ **Pending Verification Queue:** {pending_count} order(s)\n\n"
        f"💳 **Deposit Volume:**\n"
        f"   • Approved: **{total_deposits:.2f} BDT** ({count_deposits} deposits)\n\n"
        f"💵 **Withdrawal Volume:**\n"
        f"   • Processed: **{total_withdrawals:.2f} BDT** ({count_withdrawals} withdrawals)\n\n"
        f"📧 **System Emails Logs:** {len(emails)} total messages dispatched\n"
        f"⚙️ **Web Portal PIN:** `{db['settings'].get('adminSecretCode')}`"
    )

    bot.send_message(chat_id, text, parse_mode='Markdown')

# Send the System Transaction Email Ledger to Admin inside the Telegram bot
def send_email_ledger_to_admin(chat_id):
    db = load_db()
    logs = db.get('emailLogs', [])
    if len(logs) == 0:
        bot.send_message(chat_id, "📧 **System Transaction Email Ledger**\n\nNo transaction email logs found in the database.", parse_mode='Markdown')
        return

    text = "📧 **System Transaction Email Ledger (Last 10)**\n\n"
    # Show last 10 logs in reverse chronological order
    recent_logs = list(reversed(logs))[:10]
    for log in recent_logs:
        status_emoji = '✅' if log.get('status') == 'success' else '❌'
        # Strip HTML tags
        clean_body = re.sub(r'<[^>]*>', '', log.get('body', ''))
        clean_body = re.sub(r'\s+', ' ', clean_body).strip()
        if len(clean_body) > 80:
            clean_body = clean_body[:80] + '...'
        
        text += (
            f"{status_emoji} **{log.get('recipient')}**\n"
            f"*Subject:* {log.get('subject')}\n"
            f"*Msg:* {clean_body}\n\n"
        )

    bot.send_message(chat_id, text, parse_mode='Markdown')

# Modify any user's balance instantly
def handle_set_balance_command(chat_id, text):
    parts = text.split()
    if len(parts) < 3:
        bot.send_message(chat_id, "❌ **Usage error:**\n\nPlease use: `/setbalance <username> <amount>`\n\nExample: `/setbalance demo_user 1500`", parse_mode='Markdown')
        return

    username = parts[1].strip()
    try:
        amount = float(parts[2].strip())
        if amount < 0:
            raise ValueError()
    except ValueError:
        bot.send_message(chat_id, "❌ **Invalid amount!** Balance must be a positive number.")
        return

    db = load_db()
    # Find user by username
    target_user = get_user_by_username(db, username)
    
    # Check if username is a numeric Telegram ID
    if not target_user:
        try:
            tg_id = int(username)
            target_user = get_user_by_tg_id(db, tg_id)
        except ValueError:
            pass

    if not target_user:
        bot.send_message(chat_id, f"❌ **User not found!** Could not find a registered user with username or Telegram ID \"{username}\".")
        return

    old_balance = target_user['balance']
    target_user['balance'] = amount
    save_db(db)

    bot.send_message(
        chat_id,
        f"✅ **Balance Updated Successfully!**\n\n"
        f"👤 **User:** {target_user['username']}\n"
        f"🏦 **Old Balance:** {old_balance:.2f} BDT\n"
        f"💰 **New Balance:** {amount:.2f} BDT",
        parse_mode='Markdown'
    )

    # Notify the user about their balance adjustment in Telegram
    try:
        bot.send_message(
            target_user['telegramId'],
            f"📢 **Account Update!**\n\nThe administrator has updated your account balance.\n\n"
            f"💰 **New Balance:** **{amount:.2f} BDT**",
            parse_mode='Markdown'
        )
    except Exception:
        pass

# View profile info and statistics for any user
def handle_user_info_command(chat_id, text):
    parts = text.split()
    if len(parts) < 2:
        bot.send_message(chat_id, "❌ **Usage error:**\n\nPlease use: `/userinfo <username_or_telegramId>`\n\nExample: `/userinfo SystemAdmin`", parse_mode='Markdown')
        return

    username = parts[1].strip()
    db = load_db()
    target_user = get_user_by_username(db, username)

    if not target_user:
        try:
            tg_id = int(username)
            target_user = get_user_by_tg_id(db, tg_id)
        except ValueError:
            pass

    if not target_user:
        bot.send_message(chat_id, f"❌ **User not found!** Could not find a registered user with username or Telegram ID \"{username}\".")
        return

    txs = [t for t in db['transactions'] if t['telegramId'] == target_user['telegramId']]
    approved_deposits = sum(t['amount'] for t in txs if t['type'] == 'deposit' and t['status'] == 'approved')
    processed_withdraws = sum(t['amount'] for t in txs if t['type'] == 'withdrawal' and t['status'] == 'approved')

    text_msg = (
        f"🔍 **USER PROFILE DOSSIER** 🔍\n\n"
        f"👤 **Username:** {target_user['username']}\n"
        f"🆔 **Telegram ID:** `{target_user['telegramId']}`\n"
        f"📧 **Gmail:** {target_user['email']}\n"
        f"🏦 **Balance:** **{target_user['balance']:.2f} BDT**\n"
        f"🔗 **Referral Code:** `{target_user['referralCode']}`\n"
        f"👥 **Referred By:** {target_user['referredBy'] or 'None'}\n"
        f"📅 **Registered At:** {target_user.get('registeredAt', '')}\n\n"
        f"📈 **Transaction Analytics:**\n"
        f"   • Approved Deposits: **{approved_deposits:.2f} BDT**\n"
        f"   • Processed Withdrawals: **{processed_withdraws:.2f} BDT**\n"
        f"   • Total Orders Count: **{len(txs)}**"
    )

    bot.send_message(chat_id, text_msg, parse_mode='Markdown')

if __name__ == '__main__':
    print(f"Starting FOROS BANK Python Telegram Bot...")
    bot.infinity_polling()
