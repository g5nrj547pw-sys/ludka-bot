import os
import random
import asyncio
import json
import urllib.request
from flask import Flask, request
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, CommandHandler, filters

TOKEN = "8438559462:AAHUut9RgbHsmEqDxOOY90OZdiQAkgKzfss"
ADMIN_ID = 7325259543
PORT = int(os.environ.get("PORT", 10000))
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://ludka-bot-e6ky.onrender.com")

JSONBIN_ID = "6b27286b1b791d55a1ffc8a2"
JSONBIN_KEY = "$2a$10$atVKnCOWvj/TVIC9tCR5TuYFYu6abESnPBqf4rvTaCyqouhx0sBC6"
JSONBIN_URL = f"https://api.jsonbin.io/v3/b/{JSONBIN_ID}"

games = {}
balances = {}
requests_list = []

def load_data():
    global balances, requests_list
    try:
        req = urllib.request.Request(JSONBIN_URL + "/latest", headers={"X-Master-Key": JSONBIN_KEY})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode()).get("record", {})
            balances = data.get("balances", {})
            requests_list = data.get("requests", [])
    except Exception:
        balances = {}
        requests_list = []

def save_data():
    try:
        payload = json.dumps({"balances": balances, "requests": requests_list}).encode()
        req = urllib.request.Request(JSONBIN_URL, data=payload, method="PUT", headers={
            "Content-Type": "application/json",
            "X-Master-Key": JSONBIN_KEY
        })
        urllib.request.urlopen(req, timeout=10)
    except Exception:
        pass

load_data()

def gen_prizes():
    base = ["15"] * 14 + ["25"] * 4 + ["50"] * 3 + ["NFT", "100", "100"]
    random.shuffle(base)
    return base

def prize_text(prize):
    if prize == "NFT":
        return "NFT 🎁"
    return f"{prize} ⭐"

def menu():
    rows = [
        [InlineKeyboardButton("💸 Мой баланс", callback_data="balance")],
        [InlineKeyboardButton("🎁 Подать заявку на вывод", callback_data="withdraw")],
        [InlineKeyboardButton("📋 Мои заявки", callback_data="myreq")]
    ]
    return InlineKeyboardMarkup(rows)

def bal_text(user_id, first_name):
    b = balances.get(str(user_id), {"stars": 0, "nft": 0, "wins": 0, "last_group": ""})
    return (
        f"<b>Привет, {first_name}! 👋</b>\n\n"
        f"<b>💸 Твой баланс:</b>\n"
        f"<b>⭐ Звёзды: {b.get('stars', 0)}</b>\n"
        f"<b>🎁 NFT: {b.get('nft', 0)}</b>\n"
        f"<b>🏆 Выигрышей 777: {b.get('wins', 0)}</b>\n\n"
        f"<b>📕 Для вывода нужно подать заявку кнопкой ниже 👇</b>"
    )

async def cmd_start(update: Update, context):
    user = update.effective_user
    await update.message.reply_text(bal_text(user.id, user.first_name), parse_mode="HTML", reply_markup=menu())

async def on_dice(update: Update, context):
    if update.message.forward_date or update.message.forward_from or update.message.forward_from_chat:
        return
    d = update.message.dice
    if not d or d.emoji != "🎰" or d.value != 64:
        return
    user = update.effective_user
    chat_title = update.message.chat.title or "Личка"
    prizes = gen_prizes()
    rows = []
    for i in range(4):
        row = []
        for j in range(6):
            idx = i * 6 + j
            row.append(InlineKeyboardButton("🎁", callback_data=f"cell:{idx}"))
        rows.append(row)
    markup = InlineKeyboardMarkup(rows)
    msg = await update.message.reply_text(
        f"<b>🎉 Поздравляю, {user.first_name}! Выпало 777!</b>\n<b>Выбери клетку:</b>",
        parse_mode="HTML",
        reply_markup=markup
    )
    games[(update.effective_chat.id, msg.message_id)] = {
        "prizes": prizes,
        "user_id": user.id,
        "username": f"@{user.username}" if user.username else user.first_name,
        "first_name": user.first_name,
        "group": chat_title
    }

async def on_click(update: Update, context):
    q = update.callback_query
    data = q.data
    uid = str(q.from_user.id)

    if data == "balance":
        await q.answer()
        await q.edit_message_text(
            bal_text(q.from_user.id, q.from_user.first_name),
            parse_mode="HTML",
            reply_markup=menu()
        )
        return

    if data == "withdraw":
        b = balances.get(uid, {"stars": 0, "nft": 0, "wins": 0, "last_group": ""})
        if b.get("stars", 0) == 0 and b.get("nft", 0) == 0:
            await q.answer("У тебя нечего выводить")
            return
        uname = f"@{q.from_user.username}" if q.from_user.username else q.from_user.first_name
        nft_part = ", NFT: " + str(b.get("nft", 0)) if b.get("nft", 0) > 0 else ""
        group = b.get("last_group", "")
        num = len(requests_list) + 1
        req_text = (
            f"<b>📩 Заявка на вывод #{num} принята!</b>\n"
            f"<b>Сумма: {b.get('stars', 0)} ⭐{nft_part}.</b>\n"
            f"<b>🏠 Группа: {group}</b>\n"
            f"<b>Ожидай выдачи администратором</b>"
        )
        requests_list.append({
            "num": num,
            "user_id": uid,
            "name": q.from_user.first_name,
            "username": uname,
            "stars": b.get("stars", 0),
            "nft": b.get("nft", 0),
            "group": group
        })
        balances[uid] = {"stars": 0, "nft": 0, "wins": b.get("wins", 0), "last_group": group}
        save_data()
        admin_text = (
            f"<b>🎁 Заявка на вывод #{num}</b>\n"
            f"<b>От: {q.from_user.first_name} ({uname})</b>\n"
            f"<b>⭐ Звёзды: {b.get('stars', 0)}</b>\n"
            f"<b>🎁 NFT: {b.get('nft', 0)}</b>\n"
            f"<b>🏠 Группа: {group}</b>"
        )
        try:
            await context.bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML")
        except Exception:
            pass
        await q.answer("Заявка отправлена!")
        await q.edit_message_text(req_text, parse_mode="HTML", reply_markup=menu())
        return

    if data == "myreq":
        my = [r for r in requests_list if r["user_id"] == uid]
        await q.answer()
        if not my:
            await q.edit_message_text("<b>У тебя пока нет заявок.</b>", parse_mode="HTML", reply_markup=menu())
            return
        lines = [f"<b>#{r['num']}: {r['stars']} ⭐, NFT: {r['nft']}, Группа: {r.get('group', '—')}</b>" for r in my]
        await q.edit_message_text("<b>📋 Твои заявки:</b>\n" + "\n".join(lines), parse_mode="HTML", reply_markup=menu())
        return

    if not data.startswith("cell:"):
        return
    key = (q.message.chat.id, q.message.message_id)
    game = games.get(key)
    if not game:
        await q.answer("Игра не найдена")
        return
    if q.from_user.id != game["user_id"]:
        await q.answer("Эта игра не твоя!")
        return
    prizes = game["prizes"]
    idx = int(data.split(":")[1])

    r = random.random()
    if r < 0.001 and "NFT" in prizes:
        prize = "NFT"
        idx = prizes.index("NFT")
    elif r < 0.003 and "100" in prizes:
        prize = "100"
        idx = prizes.index("100")
    else:
        prize = prizes[idx]
        if prize in ("NFT", "100"):
            prize = random.choice(["15", "25", "50"])

    b = balances.get(uid, {"stars": 0, "nft": 0, "wins": 0, "last_group": ""})
    if prize == "NFT":
        b["nft"] = b.get("nft", 0) + 1
    else:
        b["stars"] = b.get("stars", 0) + int(prize)
    b["wins"] = b.get("wins", 0) + 1
    b["last_group"] = game.get("group", "")
    balances[uid] = b
    save_data()

    await q.answer(f"Приз: {prize}")
    uname = game["username"]
    fname = game["first_name"]
    chat_title = q.message.chat.title or "Личка"
    rows = []
    for i in range(4):
        row = []
        for j in range(6):
            k = i * 6 + j
            base_text = prize_text(prizes[k])
            text = f"🎯 {base_text}" if k == idx else base_text
            row.append(InlineKeyboardButton(text, callback_data="none"))
        rows.append(row)
    new_text = (
        f"<b>🎉 Поздравляю, {fname}! Выпало 777!</b>\n"
        f"<b>Твой выигрыш: {prize_text(prize)}</b>\n\n"
        f"<b>🎁 Приз игрока {fname} ({uname}):</b>\n"
        f"<b>{prize_text(prize)}</b>\n"
        f"<b>📕 Группа: {chat_title}</b>\n\n"
        f"<b>📩 Администратор уведомлён!</b>\n"
        f"<b>Чтобы вывести приз, перейди в ЛС бота и подай заявку 🏆</b>"
    )
    await q.edit_message_text(text=new_text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
    games.pop(key, None)

app_web = Flask(__name__)
tg_app = Application.builder().token(TOKEN).build()
tg_app.add_handler(CommandHandler("start", cmd_start))
tg_app.add_handler(MessageHandler(filters.Dice.ALL, on_dice))
tg_app.add_handler(CallbackQueryHandler(on_click))

main_loop = asyncio.new_event_loop()

@app_web.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(force=True)
    update = Update.de_json(data, tg_app.bot)
    asyncio.run_coroutine_threadsafe(tg_app.process_update(update), main_loop)
    return "ok"

@app_web.route("/", methods=["GET"])
def home():
    return "Bot is running"

if __name__ == "__main__":
    asyncio.set_event_loop(main_loop)
    main_loop.run_until_complete(tg_app.initialize())
    main_loop.run_until_complete(tg_app.bot.set_webhook(url=f"{RENDER_URL}/webhook"))
    main_loop.run_until_complete(tg_app.start())
    import threading
    def run_loop():
        asyncio.set_event_loop(main_loop)
        main_loop.run_forever()
    threading.Thread(target=run_loop, daemon=True).start()
    app_web.run(host="0.0.0.0", port=PORT, use_reloader=False)
