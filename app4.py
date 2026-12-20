import os
import json
import random
from flask import Flask, request
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, CommandHandler, filters

TOKEN = "8438559462:AAHUut9RgbHsmEqDxOOY90OZdiQAkgKzfss"
ADMIN_ID = 7325259543
PORT = int(os.environ.get("PORT", 10000))
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://ludka-bot-e6ky.onrender.com")
BAL_FILE = "balances.json"

games = {}

def load_bal():
    if os.path.exists(BAL_FILE):
        try:
            with open(BAL_FILE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_bal(data):
    with open(BAL_FILE, "w") as f:
        json.dump(data, f)

balances = load_bal()

def gen_prizes():
    base = ["15"] * 14 + ["25"] * 4 + ["50"] * 3 + ["NFT", "100", "100"]
    random.shuffle(base)
    return base

def menu():
    rows = [
        [InlineKeyboardButton("Баланс", callback_data="balance")],
        [InlineKeyboardButton("Подать заявку на вывод", callback_data="withdraw")]
    ]
    return InlineKeyboardMarkup(rows)

async def cmd_start(update: Update, context):
    await update.message.reply_text(
        "Привет! Это Лудка 777 🎰\nКидай слот в чат — при 777 получишь приз.",
        reply_markup=menu()
    )

async def on_dice(update: Update, context):
    d = update.message.dice
    if not d or d.emoji != "🎰" or d.value != 64:
        return
    user = update.effective_user
    prizes = gen_prizes()
    rows = []
    for i in range(4):
        row = []
        for j in range(6):
            idx = i * 6 + j
            row.append(InlineKeyboardButton("?", callback_data=f"cell:{idx}"))
        rows.append(row)
    markup = InlineKeyboardMarkup(rows)
    msg = await update.message.reply_text(
        f"🎉 Поздравляю, {user.first_name}! Выпало 777!\nВыбери клетку:",
        reply_markup=markup
    )
    games[(update.effective_chat.id, msg.message_id)] = {
        "prizes": prizes,
        "user_id": user.id,
        "username": f"@{user.username}" if user.username else user.first_name,
        "first_name": user.first_name
    }

async def on_click(update: Update, context):
    q = update.callback_query
    data = q.data

    if data == "balance":
        b = balances.get(str(q.from_user.id), {"stars": 0, "nft": 0})
        nft_text = "есть" if b.get("nft", 0) > 0 else "нет"
        await q.answer()
        await q.message.reply_text(
            f"⭐ Звёзды: {b.get('stars', 0)}\n🎁 NFT: {nft_text}"
        )
        return

    if data == "withdraw":
        uid = str(q.from_user.id)
        b = balances.get(uid, {"stars": 0, "nft": 0})
        if b.get("stars", 0) == 0 and b.get("nft", 0) == 0:
            await q.answer("У тебя нечего выводить")
            return
        uname = f"@{q.from_user.username}" if q.from_user.username else q.from_user.first_name
        nft_part = " + NFT" if b.get("nft", 0) > 0 else ""
        text = f"🎁 Заявка на вывод от {q.from_user.first_name} ({uname}): {b.get('stars', 0)} ⭐{nft_part}"
        try:
            await context.bot.send_message(ADMIN_ID, text)
        except:
            pass
        balances[uid] = {"stars": 0, "nft": 0}
        save_bal(balances)
        await q.answer("Заявка отправлена!")
        await q.message.reply_text("Заявка на вывод отправлена администратору.")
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

    uid = str(q.from_user.id)
    b = balances.get(uid, {"stars": 0, "nft": 0})
    if prize == "NFT":
        b["nft"] = b.get("nft", 0) + 1
    else:
        b["stars"] = b.get("stars", 0) + int(prize)
    balances[uid] = b
    save_bal(balances)

    await q.answer(f"Приз: {prize}")
    uname = game["username"]
    fname = game["first_name"]
    chat_title = q.message.chat.title or "Личка"
    rows = []
    for i in range(4):
        row = []
        for j in range(6):
            k = i * 6 + j
            text = f"🎯 {prizes[k]}" if k == idx else str(prizes[k])
            row.append(InlineKeyboardButton(text, callback_data="none"))
        rows.append(row)
    new_text = (
        f"<b>🎉 Поздравляю, {fname}! Выпало 777!</b>\n"
        f"<b>Твой выигрыш: {prize}</b>\n\n"
        f"<b>🎁 Приз игрока {fname} ({uname}):</b>\n"
        f"<b>{prize} ⭐</b>\n"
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

@app_web.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(force=True)
    update = Update.de_json(data, tg_app.bot)
    tg_app.update_queue.put_nowait(update)
    return "ok"

@app_web.route("/", methods=["GET"])
def home():
    return "Bot is running"

if __name__ == "__main__":
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(tg_app.initialize())
    loop.run_until_complete(tg_app.bot.set_webhook(url=f"{RENDER_URL}/webhook"))
    loop.run_until_complete(tg_app.start())
    app_web.run(host="0.0.0.0", port=PORT, use_reloader=False)
