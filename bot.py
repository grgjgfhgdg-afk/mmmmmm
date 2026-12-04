import json
import os
import time
import urllib.parse
import telebot
from telebot import types
from config import BOT_TOKEN, ADMIN_ID, ADMIN_USER, PROFIT_PERCENT
from megacenter import get_balance, get_services, place_order, check_order_status

bot = telebot.TeleBot(BOT_TOKEN)
DB_FILE = "users_db.json"
user_states = {}
services_cache = {"data": [], "last_update": 0}

# ================= إدارة قاعدة البيانات وأرقام الحسابات =================
def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "users" in data:
                    return data
        except:
            pass
    return {"next_acc": 1001, "users": {}}

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def get_or_create_user(tg_id, name=""):
    db = load_db()
    uid = str(tg_id)
    if uid not in db["users"]:
        acc_num = db["next_acc"]
        db["next_acc"] += 1
        db["users"][uid] = {
            "acc_num": acc_num,
            "balance": 0.0,
            "name": name
        }
        save_db(db)
    elif name and db["users"][uid].get("name") != name:
        db["users"][uid]["name"] = name
        save_db(db)
    return db["users"][uid]

def find_user_by_acc(acc_input):
    db = load_db()
    acc_str = str(acc_input).strip()
    for tg_id, info in db["users"].items():
        if str(info.get("acc_num")) == acc_str or tg_id == acc_str:
            return tg_id, info
    return None, None

def update_user_balance(tg_id, amount):
    db = load_db()
    uid = str(tg_id)
    if uid in db["users"]:
        db["users"][uid]["balance"] = round(float(db["users"][uid]["balance"]) + float(amount), 3)
        save_db(db)
        return db["users"][uid]["balance"]
    return 0.0

# ================= إدارة الخدمات والأسعار =================
def fetch_cached_services():
    now = time.time()
    if not services_cache["data"] or (now - services_cache["last_update"] > 600):
        res = get_services()
        if res.get("status") and "ServiceList" in res:
            services_cache["data"] = res["ServiceList"]
            services_cache["last_update"] = now
    return services_cache["data"]

def calc_price(base_price):
    price = float(base_price)
    return round(price + (price * (PROFIT_PERCENT / 100.0)), 3)

# ================= القوائم =================
def main_menu(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("🎮 شحن الألعاب والتطبيقات"),
        types.KeyboardButton("💳 تغذية حسابي / رصيدي")
    )
    markup.add(
        types.KeyboardButton("🔍 استعلام عن طلب"),
        types.KeyboardButton("📞 تواصل مع الإدارة")
    )
    if user_id == ADMIN_ID:
        markup.add(types.KeyboardButton("⚙️ لوحة تحكم المدير"))
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_states.pop(message.chat.id, None)
    uid = message.from_user.id
    name = message.from_user.first_name
    user_info = get_or_create_user(uid, name)
    
    text = (
        f"أهلاً بك يا **{name}** في **♕☜متجر بن فضل☞♕** 👑\n\n"
        f"🔢 رقم حسابك في المتجر: `{user_info['acc_num']}`\n"
        f"💰 رصيدك الحالي: **{user_info['balance']}$**\n\n"
        f"اختر الخدمة المطلوبة من القائمة بالأسفل 👇"
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=main_menu(uid))

@bot.message_handler(func=lambda m: m.text in ["💳 تغذية حسابي / رصيدي", "📞 تواصل مع الإدارة"])
def handle_deposit(message):
    uid = message.from_user.id
    name = message.from_user.first_name
    user_info = get_or_create_user(uid, name)
    acc_num = user_info['acc_num']
    
    msg_template = f"مرحباً إدارة متجر بن فضل، أرغب بتغذية حسابي رقم: {acc_num}"
    encoded_msg = urllib.parse.quote(msg_template)
    
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("💬 مراسلة الإدارة لتغذية الحساب", url=f"https://t.me{ADMIN_USER}?text={encoded_msg}"))
    
    text = (
        f"💳 **بطاقة حسابك في متجر بن فضل:**\n\n"
        f"👤 الاسم: {name}\n"
        f"🔢 رقم حسابك: `{acc_num}` *(اضغط للنسخ)*\n"
        f"💰 رصيدك المتوفر: **{user_info['balance']}$**\n\n"
        f"📌 **خطوات تغذية حسابك:**\n"
        f"1. اضغط على الزر بالأسفل للتواصل مع الإدارة.\n"
        f"2. أرسل المبلغ المطلوب مع رقم حسابك (`{acc_num}`).\n"
        f"3. سيصلك إشعار فوري من البوت عند إضافة الرصيد."
    )
    bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "🎮 شحن الألعاب والتطبيقات")
def show_categories(message):
    get_or_create_user(message.from_user.id, message.from_user.first_name)
    wait_msg = bot.reply_to(message, "⏳ جاري تحميل قائمة الألعاب والتطبيقات...")
    services = fetch_cached_services()
    
    if not services:
        res = get_services()
        err = res.get("message", "تعذر جلب القائمة حالياً.")
        bot.edit_message_text(f"❌ {err}", message.chat.id, wait_msg.message_id)
        return

    groups = []
    for s in services:
        grp = s.get("ServiceGroup", "أخرى")
        if grp not in groups:
            groups.append(grp)

    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = [types.InlineKeyboardButton(f"🎯 {grp}", callback_data=f"grp_{idx}") for idx, grp in enumerate(groups[:40])]
    markup.add(*buttons)

    bot.edit_message_text("🎮 **اختر اللعبة أو التطبيق المطلوب شحنه:**", message.chat.id, wait_msg.message_id, parse_mode="Markdown", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    services = fetch_cached_services()
    groups = []
    for s in services:
        grp = s.get("ServiceGroup", "أخرى")
        if grp not in groups:
            groups.append(grp)

    if call.data.startswith("grp_"):
        grp_idx = int(call.data.split("_")[1])
        selected_group = groups[grp_idx]
        group_services = [s for s in services if s.get("ServiceGroup") == selected_group]
        
        markup = types.InlineKeyboardMarkup(row_width=1)
        for s in group_services:
            srv_id = s.get("ServiceApiID")
            srv_name = s.get("ServiceName")
            sell_price = calc_price(s.get("Price", 0))
            markup.add(types.InlineKeyboardButton(f"{srv_name} ◄ ({sell_price}$)", callback_data=f"srv_{srv_id}"))
            
        markup.add(types.InlineKeyboardButton("🔙 رجوع للألعاب", callback_data="back_groups"))
        bot.edit_message_text(f"📦 **الباقات المتوفرة في ({selected_group}):**\nاختر الباقة للشحن:", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=markup)

    elif call.data == "back_groups":
        markup = types.InlineKeyboardMarkup(row_width=2)
        buttons = [types.InlineKeyboardButton(f"🎯 {grp}", callback_data=f"grp_{idx}") for idx, grp in enumerate(groups[:40])]
        markup.add(*buttons)
        bot.edit_message_text("🎮 **اختر اللعبة أو التطبيق المطلوب شحنه:**", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=markup)

    elif call.data.startswith("srv_"):
        srv_id = call.data.split("_")[1]
        selected_srv = next((s for s in services if str(s.get("ServiceApiID")) == str(srv_id)), None)
        
        if not selected_srv:
            bot.answer_callback_query(call.id, "الخدمة غير متوفرة حالياً.")
            return
            
        sell_price = calc_price(selected_srv.get("Price", 0))
        user_info = get_or_create_user(call.from_user.id, call.from_user.first_name)
        
        if user_info["balance"] < sell_price:
            bot.answer_callback_query(call.id, f"⚠️ رصيدك غير كافٍ! سعر الباقة {sell_price}$ ورصيدك {user_info['balance']}$", show_alert=True)
            return

        user_states[call.message.chat.id] = {
            "step": "enter_player_id",
            "service_id": srv_id,
            "service_name": selected_srv.get("ServiceName"),
            "price": sell_price
        }
        
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add(types.KeyboardButton("❌ إلغاء العملية"))
        
        msg_text = (
            f"✅ لقد اخترت: **{selected_srv.get('ServiceName')}**\n"
            f"💵 السعر: **{sell_price}$**\n\n"
            f"👤 أرسل الآن **آيدي اللاعب (Player ID)** أو رقم الحساب المطلوب شحنه:"
        )
        bot.send_message(call.message.chat.id, msg_text, parse_mode="Markdown", reply_markup=markup)

# ================= لوحة تحكم المدير =================
@bot.message_handler(func=lambda m: m.text == "⚙️ لوحة تحكم المدير" and m.from_user.id == ADMIN_ID)
def admin_panel(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        types.KeyboardButton("➕ تغذية حساب عميل"),
        types.KeyboardButton("➖ خصم من حساب عميل"),
        types.KeyboardButton("👥 قائمة العملاء وأرصدتهم"),
        types.KeyboardButton("💰 رصيدي في ميجا سنتر"),
        types.KeyboardButton("🔙 القائمة الرئيسية")
    )
    bot.send_message(message.chat.id, "⚙️ **لوحة تحكم المدير - متجر بن فضل:**\nاختر الإجراء المطلوب:", parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "🔙 القائمة الرئيسية")
def back_home(message):
    user_states.pop(message.chat.id, None)
    bot.send_message(message.chat.id, "تمت العودة للقائمة الرئيسية.", reply_markup=main_menu(message.from_user.id))

@bot.message_handler(func=lambda m: m.text == "💰 رصيدي في ميجا سنتر" and m.from_user.id == ADMIN_ID)
def admin_mega_balance(message):
    res = get_balance()
    if res.get("status"):
        bot.reply_to(message, f"💰 رصيدك الأساسي في ميجا سنتر: **{res.get('balance')}$**", parse_mode="Markdown")
    else:
        bot.reply_to(message, f"❌ خطأ: {res.get('message')}")

@bot.message_handler(func=lambda m: m.text == "👥 قائمة العملاء وأرصدتهم" and m.from_user.id == ADMIN_ID)
def admin_list_users(message):
    db = load_db()
    users = db.get("users", {})
    if not users:
        bot.reply_to(message, "لا يوجد عملاء مسجلون بعد.")
        return
    
    text = "👥 **قائمة عملاء متجر بن فضل:**\n\n"
    for tg_id, info in list(users.items())[-30:]:
        text += f"🔢 حساب `{info['acc_num']}` | {info.get('name', 'بدون اسم')} | الرصيد: **{info['balance']}$**\n"
    bot.send_message(message.chat.id, text, parse_mode="Markdown")

@bot.message_handler(func=lambda m: m.text in ["➕ تغذية حساب عميل", "➖ خصم من حساب عميل"] and m.from_user.id == ADMIN_ID)
def admin_balance_action(message):
    action = "add" if "تغذية" in message.text else "sub"
    user_states[message.chat.id] = {"step": "admin_target_acc", "action": action}
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("❌ إلغاء العملية"))
    bot.send_message(message.chat.id, "🔢 أرسل **رقم حساب العميل** (مثل: `1001`):", parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "🔍 استعلام عن طلب")
def start_status(message):
    user_states[message.chat.id] = {"step": "check_id"}
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add(types.KeyboardButton("❌ إلغاء العملية"))
    bot.send_message(message.chat.id, "🆔 أرسل **رقم الطلب (Order ID)** للاستعلام عن حالته:", parse_mode="Markdown", reply_markup=markup)

@bot.message_handler(func=lambda m: m.text == "❌ إلغاء العملية")
def cancel_action(message):
    user_states.pop(message.chat.id, None)
    bot.send_message(message.chat.id, "✅ تم إلغاء العملية.", reply_markup=main_menu(message.from_user.id))

# ================= معالجة الخطوات المتتابعة =================
@bot.message_handler(func=lambda m: m.chat.id in user_states)
def process_steps(message):
    chat_id = message.chat.id
    state = user_states[chat_id]
    step = state.get("step")

    if step == "enter_player_id":
        player_id = message.text.strip()
        srv_id = state["service_id"]
        srv_name = state["service_name"]
        price = state["price"]
        user_states.pop(chat_id, None)

        user_info = get_or_create_user(message.from_user.id, message.from_user.first_name)
        if user_info["balance"] < price:
            bot.send_message(chat_id, "⚠️ رصيدك غير كافٍ لإتمام العملية.", reply_markup=main_menu(message.from_user.id))
            return

        update_user_balance(message.from_user.id, -price)
        unique_ref = f"{user_info['acc_num']}_{int(time.time())}"
        
        wait_msg = bot.send_message(chat_id, "⏳ جاري تنفيذ طلب الشحن مباشرة...", reply_markup=main_menu(message.from_user.id))
        res = place_order(srv_id, unique_ref, player_id)

        if res.get("status"):
            new_bal = get_or_create_user(message.from_user.id)["balance"]
            success_text = (
                f"✅ **تم تنفيذ طلبك بنجاح في متجر بن فضل!**\n\n"
                f"📦 الباقة: {srv_name}\n"
                f"🆔 رقم الطلب: `{res.get('orderid')}`\n"
                f"🎮 الآيدي المشحون: `{player_id}`\n"
                f"💵 المبلغ المخصوم: **{price}$**\n"
                f"💰 رصيدك المتبقي: **{new_bal}$**"
            )
            bot.edit_message_text(success_text, chat_id, wait_msg.message_id, parse_mode="Markdown")
        else:
            refunded_bal = update_user_balance(message.from_user.id, price)
            error_text = (
                f"❌ **فشل تنفيذ الطلب وتم إعادة المبلغ لحسابك!**\n"
                f"السبب: {res.get('message')}\n"
                f"💰 رصيدك الحالي: **{refunded_bal}$**"
            )
            bot.edit_message_text(error_text, chat_id, wait_msg.message_id, parse_mode="Markdown")

    elif step == "admin_target_acc" and message.from_user.id == ADMIN_ID:
        target_tg_id, target_info = find_user_by_acc(message.text)
        if not target_tg_id:
            bot.reply_to(message, "⚠️ لم يتم العثور على عميل بهذا الرقم! تأكد من رقم الحساب وأعد المحاولة.")
            return
            
        state["target_tg_id"] = target_tg_id
        state["target_acc"] = target_info["acc_num"]
        state["step"] = "admin_amount"
        
        bot.send_message(
            chat_id, 
            f"👤 العميل: **{target_info.get('name')}**\n🔢 رقم الحساب: `{target_info['acc_num']}`\n💰 رصيده الحالي: **{target_info['balance']}$**\n\n💵 أرسل الآن **المبلغ بالدولار**:", 
            parse_mode="Markdown"
        )

    elif step == "admin_amount" and message.from_user.id == ADMIN_ID:
        try:
            amount = float(message.text.strip())
            target_tg_id = state["target_tg_id"]
            target_acc = state["target_acc"]
            action = state["action"]
            user_states.pop(chat_id, None)

            final_amount = amount if action == "add" else -amount
            new_bal = update_user_balance(target_tg_id, final_amount)
            
            bot.send_message(
                chat_id, 
                f"✅ تمت العملية بنجاح!\n🔢 رقم الحساب: `{target_acc}`\n💰 الرصيد الجديد: **{new_bal}$**", 
                parse_mode="Markdown", 
                reply_markup=main_menu(ADMIN_ID)
            )
            
            if action == "add":
                try:
                    bot.send_message(
                        int(target_tg_id), 
                        f"🎉 **تم تغذية حسابك في متجر بن فضل!**\n🔢 رقم حسابك: `{target_acc}`\n➕ المبلغ المضاف: **{amount}$**\n💰 رصيدك الحالي: **{new_bal}$**", 
                        parse_mode="Markdown"
                    )
                except:
                    pass
        except ValueError:
            bot.reply_to(message, "⚠️ يرجى إدخال رقم صحيح للمبلغ.")

    elif step == "check_id":
        order_id = message.text.strip()
        user_states.pop(chat_id, None)
        wait_msg = bot.send_message(chat_id, "⏳ جاري فحص حالة الطلب...", reply_markup=main_menu(message.from_user.id))
        res = check_order_status(order_id)
        
        if res.get("status"):
            status_map = {1: "تم استلام الطلب 📥", 2: "قيد التنفيذ ⏳", 4: "تم التنفيذ بنجاح ✅", 5: "مرفوض / مسترجع ❌"}
            state_desc = status_map.get(res.get("progress"), "غير معروف")
            result_info = res.get("result") or "لا توجد تفاصيل إضافية"
            bot.edit_message_text(f"📊 **حالة الطلب ({order_id}):**\n📌 الحالة: **{state_desc}**\n📄 التفاصيل:\n`{result_info}`", chat_id, wait_msg.message_id, parse_mode="Markdown")
        else:
            bot.edit_message_text(f"❌ خطأ: {res.get('msg')}", chat_id, wait_msg.message_id)

if __name__ == "__main__":
    print("✅ بوت متجر بن فضل يعمل الآن...")
    bot.infinity_polling(timeout=60, long_polling_timeout=60)
