import os
import random
import threading
from flask import Flask
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, filters
from telegram import InlineKeyboardMarkup, InlineKeyboardButton

TOKEN = "8438559462:AAHUut9RgbHsmEqDxOOY90OZdiQAkgKzfss"
PORT = int(os.environ.get("PORT", 10000))
games = {}

def gen_prizes():
    base = ["15"] * 14 + ["25"] * 4 + ["50"] * 3 + ["NFT", "100", "100"]
    random.shuffle(base)
    return base

async def on_dice(update, context):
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

async def on_click(update, context):
    q = update.callback_query
    data = q.data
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

@app_web.route("/")
def home():
    return "Bot is running"

def run_flask():
    app_web.run(host="0.0.0.0", port=PORT, use_reloader=False)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.Dice.ALL, on_dice))
    app.add_handler(CallbackQueryHandler(on_click))
    app.run_polling()
