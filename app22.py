import os
import random
import asyncio
import json
import urllib.request
import urllib.parse
from flask import Flask, request
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, MessageHandler, CallbackQueryHandler, CommandHandler, filters

TOKEN = "8438559462:AAHUut9RgbHsmEqDxOOY90OZdiQAkgKzfss"
ADMIN_ID = 7325259543
ALLOWED_CHATS = [-1005762472766]
PORT = int(os.environ.get("PORT", 10000))
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://ludka-bot-e6ky.onrender.com")

SUPABASE_URL = "https://vnapqdbggjiffhhyyeav.supabase.co"
SUPABASE_KEY = "sb_publishable_F2icwdCh7xq7rX52-suOTw_Emf1d3xt"

games = {}
pending_edit = {}
menu_msg = {}

def sb_get(table, params=""):
    url = f"{SUPABASE_URL}/rest/v1/{table}?select=*{params}"
    req = urllib.request.Request(url, headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

def sb_post(table, data):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    payload = json.dumps(data).encode()
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal"
    })
    urllib.request.urlopen(req, timeout=10)

def sb_patch(table, filter_q, data):
    url = f"{SUPABASE_URL}/rest/v1/{table}?{filter_q}"
    payload = json.dumps(data).encode()
    req = urllib.request.Request(url, data=payload, method="PATCH", headers={
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal"
    })
    urllib.request.urlopen(req, timeout=10)

def sb_upsert(table, data):
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    payload = json.dumps(data).encode()
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates"
    })
    urllib.request.urlopen(req, timeout=10)

def load_balances():
    try:
        rows = sb_get("balances")
        return {r["user_id"]: r for r in rows}
    except Exception:
        return {}

def save_balance(uid, b):
    try:
        sb_upsert("balances", {"user_id": str(uid), **b})
    except Exception:
        pass

def load_requests():
    try:
        return sb_get("requests", "&order=num.asc")
    except Exception:
        return []

def save_request(req):
    try:
        sb_post("requests", req)
    except Exception:
        pass

def update_request(num, status):
    try:
        sb_patch("requests", f"num=eq.{num}", {"status": status})
    except Exception:
        pass

def add_log(text):
    try:
        sb_post("logs", {"text": text})
    except Exception:
        pass

def load_logs(limit=50):
    try:
        return sb_get("logs", f"&order=id.desc&limit={limit}")
    except Exception:
        return []

def gen_prizes():
    base = ["15"] * 14 + ["25"] * 4 + ["50"] * 3 + ["NFT", "100", "100"]
    random.shuffle(base)
    return base

def prize_text(prize):
    return "NFT" if prize == "NFT" else str(prize)

def prize_text_star(prize):
    return "NFT 🎁" if prize == "NFT" else f"{prize} ⭐"

def menu(is_admin=False):
    rows = [
        [InlineKeyboardButton("💸 Мой баланс", callback_data="balance")],
        [InlineKeyboardButton("🎁 Подать заявку на вывод", callback_data="withdraw")],
        [InlineKeyboardButton("📋 Мои заявки", callback_data="myreq")],
        [InlineKeyboardButton("🏆 Топ-10", callback_data="top")]
    ]
    if is_admin:
        rows.append([InlineKeyboardButton("🛠 Админ-панель", callback_data="admin_menu")])
    return InlineKeyboardMarkup(rows)

def bal_text(user_id, first_name):
    balances = load_balances()
    b = balances.get(str(user_id), {"stars": 0, "nft": 0, "wins": 0})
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
    is_admin = user.id == ADMIN_ID
    msg = await update.message.reply_text(bal_text(user.id, user.first_name), parse_mode="HTML", reply_markup=menu(is_admin))
    menu_msg[user.id] = (msg.chat.id, msg.message_id)
    try:
        await update.message.delete()
    except Exception:
        pass

async def cmd_admin(update: Update, context):
    if update.effective_user.id != ADMIN_ID:
        return
    rows = [
        [InlineKeyboardButton("📋 Активные заявки", callback_data="admin")],
        [InlineKeyboardButton("📜 Лог действий", callback_data="admin_log")],
        [InlineKeyboardButton("👤 Баланс игрока", callback_data="adm_user_bal")],
        [InlineKeyboardButton("✏️ Изменить баланс", callback_data="adm_edit")],
        [InlineKeyboardButton("⬅️ В меню", callback_data="back_menu")]
    ]
    msg = await update.message.reply_text("<b>🛠 Админ-панель:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
    menu_msg[update.effective_user.id] = (msg.chat.id, msg.message_id)
    try:
        await update.message.delete()
    except Exception:
        pass

async def on_dice(update: Update, context):
    m = update.message
    if m.chat.type == "private":
        return
    if m.chat.id not in ALLOWED_CHATS:
        return
    if getattr(m, "forward_origin", None) or getattr(m, "forward_from", None) or getattr(m, "forward_from_chat", None):
        return
    d = m.dice
    if not d or d.emoji != "🎰" or d.value != 64:
        return
    user = update.effective_user
    chat_title = m.chat.title or "Личка"
    chat_user = f"@{m.chat.username}" if getattr(m.chat, "username", None) else "без юза"
    prizes = gen_prizes()
    rows = []
    for i in range(4):
        row = []
        for j in range(6):
            idx = i * 6 + j
            row.append(InlineKeyboardButton("🎁", callback_data=f"cell:{idx}"))
        rows.append(row)
    markup = InlineKeyboardMarkup(rows)
    msg = await m.reply_text(
        f"<b>🎉 Поздравляю, {user.first_name}! Выпало 777!</b>\n<b>Выбери клетку:</b>",
        parse_mode="HTML",
        reply_markup=markup
    )
    games[(m.chat.id, msg.message_id)] = {
        "prizes": prizes,
        "user_id": user.id,
        "username": f"@{user.username}" if user.username else user.first_name,
        "first_name": user.first_name,
        "group": chat_title,
        "group_user": chat_user
    }

async def on_click(update: Update, context):
    q = update.callback_query
    data = q.data
    uid = str(q.from_user.id)
    is_admin = q.from_user.id == ADMIN_ID
    balances = load_balances()

    if data == "balance":
        await q.answer()
        b = balances.get(uid, {"stars": 0, "nft": 0, "wins": 0})
        hist = [l["text"] for l in load_logs(50) if uid in l["text"]][-5:]
        extra = "\n".join([f"<b>• {h}</b>" for h in hist]) if hist else "<b>—</b>"
        text = (
            f"<b>👤 Личный кабинет</b>\n\n"
            f"<b>💸 Звёзды: {b.get('stars', 0)}</b>\n"
            f"<b>🎁 NFT: {b.get('nft', 0)}</b>\n"
            f"<b>🏆 Выигрышей 777: {b.get('wins', 0)}</b>\n"
            f"<b>🏠 Последняя группа: {b.get('last_group', '—')}</b>\n\n"
            f"<b>📜 Последние действия:</b>\n{extra}"
        )
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=menu(is_admin))
        return

    if data == "top":
        await q.answer()
        players = sorted(balances.items(), key=lambda x: x[1].get("stars", 0), reverse=True)[:10]
        if not players:
            await q.edit_message_text("<b>🏆 Топ пока пуст.</b>", parse_mode="HTML", reply_markup=menu(is_admin))
            return
        lines = []
        for i, (pid, b) in enumerate(players, 1):
            nick = b.get("nick") or pid
            lines.append(f"<b>{i}. {nick} — {b.get('stars', 0)} ⭐, NFT: {b.get('nft', 0)}, 777: {b.get('wins', 0)}</b>")
        await q.edit_message_text("<b>🏆 Топ-10 игроков:</b>\n\n" + "\n".join(lines), parse_mode="HTML", reply_markup=menu(is_admin))
        return

    if data == "withdraw":
        b = balances.get(uid, {"stars": 0, "nft": 0, "wins": 0})
        if b.get("stars", 0) < 15 and b.get("nft", 0) == 0:
            await q.answer("Минимум для вывода — 15 ⭐")
            return
        uname = f"@{q.from_user.username}" if q.from_user.username else q.from_user.first_name
        group = b.get("last_group", "")
        group_user = b.get("last_group_user", "")
        all_reqs = load_requests()
        num = (max([r["num"] for r in all_reqs]) + 1) if all_reqs else 1
        req_text = (
            f"<b>📩 Заявка на вывод #{num} принята!</b>\n"
            f"<b>Сумма: {b.get('stars', 0)} ⭐, NFT: {b.get('nft', 0)}.</b>\n"
            f"<b>🏠 Группа: {group}</b>\n"
            f"<b>🔗 Юз группы: {group_user}</b>\n"
            f"<b>Ожидай выдачи администратором</b>"
        )
        save_request({
            "num": num, "user_id": uid, "name": q.from_user.first_name,
            "username": uname, "stars": b.get("stars", 0), "nft": b.get("nft", 0),
            "group_name": group, "group_user": group_user, "status": "pending"
        })
        save_balance(uid, {"stars": 0, "nft": 0, "wins": b.get("wins", 0), "last_group": group, "last_group_user": group_user, "nick": b.get("nick", q.from_user.first_name)})
        add_log(f"📩 Заявка #{num} от {q.from_user.first_name} ({uname}): {b.get('stars', 0)} ⭐, NFT: {b.get('nft', 0)}")
        admin_text = (
            f"<b>🎁 Новая заявка на вывод #{num}</b>\n"
            f"<b>От: {q.from_user.first_name} ({uname})</b>\n"
            f"<b>⭐ Звёзды: {b.get('stars', 0)}</b>\n"
            f"<b>🎁 NFT: {b.get('nft', 0)}</b>\n"
            f"<b>🏠 Группа: {group}</b>\n"
            f"<b>🔗 Юз группы: {group_user}</b>"
        )
        try:
            await context.bot.send_message(ADMIN_ID, admin_text, parse_mode="HTML")
        except Exception:
            pass
        await q.answer("Заявка отправлена!")
        await q.edit_message_text(req_text, parse_mode="HTML", reply_markup=menu(is_admin))
        return

    if data == "myreq":
        all_reqs = load_requests()
        my = [r for r in all_reqs if str(r["user_id"]) == uid]
        await q.answer()
        if not my:
            await q.edit_message_text("<b>У тебя пока нет заявок.</b>", parse_mode="HTML", reply_markup=menu(is_admin))
            return
        lines = []
        for r in my:
            st = r.get("status", "pending")
            emoji = "⏳" if st == "pending" else ("✅" if st == "done" else "❌")
            lines.append(f"<b>{emoji} #{r['num']}: {r['stars']} ⭐, NFT: {r['nft']}, Группа: {r.get('group_name', '—')}</b>")
        await q.edit_message_text("<b>📋 Твои заявки:</b>\n" + "\n".join(lines), parse_mode="HTML", reply_markup=menu(is_admin))
        return

    if data == "admin" and is_admin:
        all_reqs = load_requests()
        pending = [r for r in all_reqs if r.get("status", "pending") == "pending"]
        await q.answer()
        if not pending:
            await q.edit_message_text("<b>📋 Активных заявок нет.</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
            return
        rows = []
        for r in pending:
            rows.append([InlineKeyboardButton(f"#{r['num']} {r['name']} — {r['stars']}⭐ NFT:{r['nft']}", callback_data=f"adm_view:{r['num']}")])
        rows.append([InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")])
        await q.edit_message_text("<b>🛠 Активные заявки:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data == "admin_menu" and is_admin:
        await q.answer()
        rows = [
            [InlineKeyboardButton("📋 Активные заявки", callback_data="admin")],
            [InlineKeyboardButton("📜 Лог действий", callback_data="admin_log")],
            [InlineKeyboardButton("👤 Баланс игрока", callback_data="adm_user_bal")],
            [InlineKeyboardButton("✏️ Изменить баланс", callback_data="adm_edit")],
            [InlineKeyboardButton("⬅️ В меню", callback_data="back_menu")]
        ]
        await q.edit_message_text("<b>🛠 Админ-панель:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data == "admin_log" and is_admin:
        await q.answer()
        logs = load_logs(20)
        if not logs:
            await q.edit_message_text("<b>📜 Лог пуст.</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
            return
        text = "<b>📜 Лог действий:</b>\n\n" + "\n".join([f"<b>{l['text']}</b>" for l in logs])
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        return

    if data == "back_menu":
        await q.answer()
        await q.edit_message_text(bal_text(q.from_user.id, q.from_user.first_name), parse_mode="HTML", reply_markup=menu(is_admin))
        return

    if data.startswith("adm_view:") and is_admin:
        num = int(data.split(":")[1])
        all_reqs = load_requests()
        req = next((r for r in all_reqs if r["num"] == num), None)
        if not req:
            await q.answer("Заявка не найдена")
            return
        await q.answer()
        text = (
            f"<b>🛠 Заявка #{req['num']}</b>\n"
            f"<b>От: {req['name']} ({req['username']})</b>\n"
            f"<b>⭐ Звёзды: {req['stars']}</b>\n"
            f"<b>🎁 NFT: {req['nft']}</b>\n"
            f"<b>🏠 Группа: {req.get('group_name', '—')}</b>\n"
            f"<b>🔗 Юз группы: {req.get('group_user', '—')}</b>\n"
            f"<b>Статус: {req.get('status', 'pending')}</b>"
        )
        rows = [
            [InlineKeyboardButton("✅ Выполнена", callback_data=f"adm_done:{num}")],
            [InlineKeyboardButton("❌ Отменить (вернуть баланс)", callback_data=f"adm_cancel:{num}")],
            [InlineKeyboardButton("⬅️ Назад", callback_data="admin")]
        ]
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("adm_done:") and is_admin:
        num = int(data.split(":")[1])
        update_request(num, "done")
        add_log(f"✅ Заявка #{num} выполнена")
        await q.answer("Выполнена")
        try:
            all_reqs = load_requests()
            req = next((r for r in all_reqs if r["num"] == num), None)
            if req:
                await context.bot.send_message(int(req["user_id"]), f"<b>✅ Твоя заявка #{num} выполнена!</b>", parse_mode="HTML")
        except Exception:
            pass
        await q.edit_message_text(f"<b>✅ Заявка #{num} выполнена.</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        return

    if data.startswith("adm_cancel:") and is_admin:
        num = int(data.split(":")[1])
        all_reqs = load_requests()
        req = next((r for r in all_reqs if r["num"] == num), None)
        if not req:
            await q.answer("Заявка не найдена")
            return
        update_request(num, "cancelled")
        uid2 = str(req["user_id"])
        b = balances.get(uid2, {"stars": 0, "nft": 0, "wins": 0, "last_group": "", "last_group_user": "", "nick": req.get("name", "")})
        b["stars"] = b.get("stars", 0) + int(req.get("stars", 0))
        b["nft"] = b.get("nft", 0) + int(req.get("nft", 0))
        save_balance(uid2, b)
        add_log(f"❌ Заявка #{num} отменена (игрок {req['name']})")
        await q.answer("Отменена, баланс возвращён")
        try:
            await context.bot.send_message(int(uid2), f"<b>❌ Твоя заявка #{num} отменена. Баланс возвращён.</b>", parse_mode="HTML")
        except Exception:
            pass
        await q.edit_message_text(f"<b>❌ Заявка #{num} отменена, баланс возвращён.</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        return

    if data == "adm_user_bal" and is_admin:
        await q.answer()
        pending_edit[q.from_user.id] = {"mode": "view_bal"}
        await q.edit_message_text("<b>👤 Введи ID или @username игрока:</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        return

    if data == "adm_edit" and is_admin:
        await q.answer()
        pending_edit[q.from_user.id] = {"mode": "edit_bal"}
        await q.edit_message_text("<b>✏️ Введи ID и через пробел: +звёзды или -звёзды (например: 123456789 +50)</b>", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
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

    b = balances.get(uid, {"stars": 0, "nft": 0, "wins": 0, "last_group": "", "last_group_user": "", "nick": q.from_user.first_name})
    if prize == "NFT":
        b["nft"] = b.get("nft", 0) + 1
    else:
        b["stars"] = b.get("stars", 0) + int(prize)
    b["wins"] = b.get("wins", 0) + 1
    b["last_group"] = game.get("group", "")
    b["last_group_user"] = game.get("group_user", "")
    b["nick"] = q.from_user.first_name
    save_balance(uid, b)
    add_log(f"🎰 {game['first_name']} выбил {prize_text_star(prize)} в {game.get('group', '—')}")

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
        f"<b>Твой выигрыш: {prize_text_star(prize)}</b>\n\n"
        f"<b>🎁 Приз игрока {fname} ({uname}):</b>\n"
        f"<b>{prize_text_star(prize)}</b>\n"
        f"<b>📕 Группа: {chat_title}</b>\n\n"
        f"<b>📩 Администратор уведомлён!</b>\n"
        f"<b>Чтобы вывести приз, перейди в ЛС бота и подай заявку 🏆</b>"
    )
    await q.edit_message_text(text=new_text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(rows))
    games.pop(key, None)

async def on_text(update: Update, context):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        return
    state = pending_edit.get(user_id)
    if not state:
        return
    text = (update.message.text or "").strip()
    try:
        await update.message.delete()
    except Exception:
        pass
    chat_id, msg_id = menu_msg.get(user_id, (update.effective_chat.id, None))
    balances = load_balances()

    if state["mode"] == "view_bal":
        target = text.lstrip("@")
        found = None
        for k, v in balances.items():
            if k == text or k.lower() == target.lower():
                found = (k, v)
                break
        pending_edit.pop(user_id, None)
        if found:
            k, v = found
            out = (
                f"<b>👤 Игрок {k}</b>\n"
                f"<b>⭐ Звёзды: {v.get('stars', 0)}</b>\n"
                f"<b>🎁 NFT: {v.get('nft', 0)}</b>\n"
                f"<b>🏆 Выигрышей: {v.get('wins', 0)}</b>\n"
                f"<b>🏠 Последняя группа: {v.get('last_group', '—')}</b>"
            )
        else:
            out = "<b>Игрок не найден.</b>"
        if msg_id:
            await context.bot.edit_message_text(out, chat_id=chat_id, message_id=msg_id, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        else:
            await update.message.reply_text(out, parse_mode="HTML")
        return

    if state["mode"] == "edit_bal":
        parts = text.split()
        pending_edit.pop(user_id, None)
        if len(parts) < 2:
            out = "<b>Формат: ID +50</b>"
        else:
            target, amount = parts[0], parts[1]
            try:
                delta = int(amount)
                b = balances.get(target, {"stars": 0, "nft": 0, "wins": 0, "last_group": "", "last_group_user": "", "nick": ""})
                b["stars"] = max(0, b.get("stars", 0) + delta)
                save_balance(target, b)
                add_log(f"✏️ Админ изменил баланс {target} на {delta:+d} ⭐")
                out = f"<b>Баланс {target} изменён на {delta:+d} ⭐. Теперь: {b['stars']} ⭐</b>"
                try:
                    await context.bot.send_message(int(target), f"<b>Твой баланс изменён администратором на {delta:+d} ⭐</b>", parse_mode="HTML")
                except Exception:
                    pass
            except:
                out = "<b>Сумма должна быть числом</b>"
        if msg_id:
            await context.bot.edit_message_text(out, chat_id=chat_id, message_id=msg_id, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Назад", callback_data="admin_menu")]]))
        else:
            await update.message.reply_text(out, parse_mode="HTML")
        return

app_web = Flask(__name__)
tg_app = Application.builder().token(TOKEN).build()
tg_app.add_handler(CommandHandler("start", cmd_start))
tg_app.add_handler(CommandHandler("admin", cmd_admin))
tg_app.add_handler(MessageHandler(filters.Dice.ALL, on_dice))
tg_app.add_handler(CallbackQueryHandler(on_click))
tg_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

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
