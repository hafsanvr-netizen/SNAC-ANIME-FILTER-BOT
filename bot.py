"""Anime Search Bot for Telegram (python-telegram-bot v21)."""
import asyncio
import json
import logging
import os
import re
import threading
import time
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

from telegram import (BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto,
                      Update)
from telegram.constants import ParseMode
from telegram.ext import (Application, ApplicationHandlerStop, CallbackQueryHandler,
                          CommandHandler, ContextTypes, MessageHandler, TypeHandler, filters)

from core import (DB, MOOD_HELP, MOOD_NAMES, build_caption, esc, load_env, norm, parse_caption,
                  parse_suggest, split_filters, tg_post)
from web import start_server

load_env()
TOKEN = os.environ.get("BOT_TOKEN", "")
ADMINS = [int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x]
POWERED_BY = os.environ.get("POWERED_BY", "SNAC Hindi Dub Anime")
ICONS = os.environ.get("PREMIUM_ICONS", "1") != "0"
COOLDOWN = float(os.environ.get("COOLDOWN_SECONDS", "3"))
WATCH = "𝗪𝗮𝘁𝗰𝗵 𝗡𝗼𝘄"  # inline বাটনে bold সম্ভব না, তাই bold Unicode অক্ষর (ইমোজি ছাড়া)

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("anime-bot")
db = DB(os.environ.get("DB_PATH", "anime.db"), os.environ.get("DATABASE_URL"))
_last_use = {}


# ───────────────────────── keep-alive web server (Render free) ─────────────────────────
def keep_alive():
    """Render Web Service এ port খোলা রাখে, আর নিজেকে ping করে যাতে ঘুমিয়ে না পড়ে।"""
    port = int(os.environ.get("PORT", "10000"))
    start_server(port, Control)
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if url:
        def ping():
            while True:
                time.sleep(600)
                try:
                    urllib.request.urlopen(url.rstrip("/") + "/health", timeout=20).read()
                except Exception:
                    pass
        threading.Thread(target=ping, daemon=True).start()
    log.info("Health server on port %s", port)


EXTRA_ADMINS = set(db.admins())  # /add_admin দিয়ে যোগ করা admin
BD_KEY = "backup_group"
BACKUP_EVERY = 6 * 3600  # ৬ ঘণ্টা পরপর
POWERED_URL = os.environ.get("POWERED_URL", "https://t.me/SNAC_hindi_anime")

# ── পার্মানেন্ট সেটিং (প্রতিবার চালুর সময় নিজে নিজে যোগ হয়, ডাটা মুছলেও ফিরে আসে) ──
PERM_CHANNELS = (-1004461206049, -1003951185701)   # /add_channel
PERM_GROUPS = (-1003989979649,)                    # /anime_filter_allow
PERM_BACKUP_GROUP = -1006012735036                 # /snac_backup_file_group


def seed():
    for c in PERM_CHANNELS:
        db.add_channel(c)
    for g in PERM_GROUPS:
        db.allow_group(g)
    if not db.get_setting(BD_KEY):
        db.set_setting(BD_KEY, PERM_BACKUP_GROUP)


seed()
STATE = {"on": db.get_setting("bot_enabled") != "0"}  # website থেকে চালু/বন্ধ


def do_filter_off(text):
    """/filter_off এবং ওয়েবসাইট দুই জায়গাতেই এটা ব্যবহার হয়। কমা দিয়ে একাধিক filter দেওয়া যায়।"""
    names = split_filters(text)
    if not names:
        return "Filter name missing"
    lines, orphan = [], 0
    for k in names:
        n, orphan = db.remove_filter(k)
        lines.append(f"'{k}' removed from {n} anime" if n else f"'{k}' not found")
    if orphan:
        lines.append(f"Note: {orphan} anime now have no filter and can't be searched")
    return "; ".join(lines)


class Control:
    """ওয়েবসাইটের control panel এর জন্য।"""
    password = os.environ.get("WEB_PASSWORD", "medusa")
    secret = TOKEN or "snac"

    @staticmethod
    def enabled():
        return STATE["on"]

    @staticmethod
    def set_enabled(v):
        STATE["on"] = bool(v)
        db.set_setting("bot_enabled", "1" if v else "0")

    @staticmethod
    def overview():
        s = db.stats()
        return {"total": db.count(), "movies": s.get("movie", 0), "seasons": s.get("season", 0),
                "channels": db.channels(), "groups": db.groups(), "owners": list(ADMINS),
                "admins": sorted(EXTRA_ADMINS), "backup_group": db.get_setting(BD_KEY),
                "last_backup": db.get_setting("last_backup"),
                "perm_channels": list(PERM_CHANNELS), "perm_groups": list(PERM_GROUPS)}

    @staticmethod
    def library(view, q):
        return db.library(view, q)

    @staticmethod
    def filters(q):
        return db.list_filters(q)

    @staticmethod
    def post(target, text, bold, file):
        """ওয়েবসাইট থেকে লেখা/ছবি/ভিডিও/ফাইল allowed গ্রুপ বা চ্যানেলে পাঠায়।"""
        o = Control.overview()
        allowed = {int(x) for x in o["groups"] + o["channels"]}
        if o["backup_group"]:
            allowed.add(int(o["backup_group"]))
        try:
            chat = int(target)
        except ValueError:
            return False, "Invalid target"
        if chat not in allowed:
            return False, "Target not allowed"
        return tg_post(TOKEN, chat, text, bold, file)

    @staticmethod
    def export_bytes():
        return json.dumps(db.export_all(), ensure_ascii=False, indent=1).encode("utf-8")

    @staticmethod
    def import_bytes(raw):
        try:
            data = json.loads(raw.decode("utf-8"))
            if not data.get("snac_backup"):
                raise ValueError
        except Exception:
            return "Invalid SNAC backup file"
        added, skipped = db.import_all(data)
        EXTRA_ADMINS.update(db.admins())
        seed()
        return f"Restore complete: {added} added, {skipped} already existed"

    @staticmethod
    def act(op, val):
        val = (val or "").strip()
        if op == "toggle":
            Control.set_enabled(val == "start")
            return "BOT ONLINE" if val == "start" else "BOT STOPPED"
        if op == "dedupe":
            return f"Removed {db.remove_duplicates()} duplicate entries"
        if op == "filter_off":
            return do_filter_off(val)
        if not re.fullmatch(r"-?\d+", val):
            return "Invalid number"
        n = int(val)
        if op == "add_channel":
            db.add_channel(n)
            return f"Channel added: {n}"
        if op == "rm_channel":
            if n in PERM_CHANNELS:
                return "Permanent channel can't be removed"
            db.remove_channel(n)
            return "Channel removed"
        if op == "add_group":
            db.allow_group(n)
            return f"Group allowed: {n}"
        if op == "rm_group":
            if n in PERM_GROUPS:
                return "Permanent group can't be removed"
            db.disallow_group(n)
            return "Group removed"
        if op == "set_bd":
            db.set_setting(BD_KEY, n)
            return f"Backup group set: {n}"
        if op == "add_admin":
            if n in ADMINS:
                return "Already an owner"
            db.add_admin(n)
            EXTRA_ADMINS.add(n)
            return f"Admin added: {n}"
        if op == "rm_admin":
            if n in ADMINS:
                return "Owner can't be removed"
            db.remove_admin(n)
            EXTRA_ADMINS.discard(n)
            return "Admin removed"
        if op == "del_anime":
            return "Anime deleted" if db.delete_anime(n) else "Anime not found"
        return "Unknown action"


def is_admin(uid):
    return uid in ADMINS or uid in EXTRA_ADMINS


def kb(*rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in r] for r in rows])


# ───────────────────────── card sender ─────────────────────────
def card_markup(a, more=None):
    rows = [[InlineKeyboardButton(WATCH, url=a["link"])]]
    if more:
        rows.append([InlineKeyboardButton("🎲 Another one", callback_data=more)])
    return InlineKeyboardMarkup(rows)


async def send_card(bot, chat_id, a, reply_to=None, more=None):
    markup = card_markup(a, more)
    await bot.send_photo(
        chat_id, a["photo_id"], caption=build_caption(a, ICONS, POWERED_BY, POWERED_URL),
        parse_mode=ParseMode.HTML, reply_markup=markup,
        reply_to_message_id=reply_to, allow_sending_without_reply=True)


# ───────────────────────── admin flow ─────────────────────────
def summary(p):
    d = p["data"]
    extra = ""
    if d.get("type") == "movie":
        extra = f" • Movie {d.get('movie', '')}"
    elif d.get("season"):
        extra = f" • Season {d['season']}"
    return f"<b>{esc(d.get('title') or '?')}</b>{esc(extra)}"


async def send_prompt(context, p):
    owner, pid, st = p["owner"], p["id"], p["status"]
    head = f"📥 <b>নতুন পোস্ট</b>: {summary(p)}\n\n"
    markup = None
    if st == "ask_title":
        text = head + "❓ নাম বুঝতে পারিনি। <b>Anime এর নাম</b> লিখে পাঠাও।"
        markup = kb([("⏭ Skip", f"a:skip:{pid}")])
    elif st == "ask_type":
        text = head + "❓ এটা Movie নাকি Season?"
        markup = kb([("🎬 Movie", f"a:type:{pid}:movie"), ("🍿 Season", f"a:type:{pid}:season")],
                    [("⏭ Skip", f"a:skip:{pid}")])
    elif st == "ask_filters":
        text = (head + "🔎 <b>Filter নাম</b> দাও (কমা দিয়ে আলাদা করে)\nলিংক পোস্ট থেকেই নেওয়া হবে।\n"
                "উদাহরণ: <code>Re : zero, Re zero, Re:zero</code>")
        rows = []
        old = db.find_by_title(p["data"].get("title"))
        if old:
            rows.append([("♻️ আগের filter ব্যবহার করো", f"a:reuse:{pid}")])
        rows.append([("⏭ Skip", f"a:skip:{pid}")])
        markup = kb(*rows)
    else:  # ask_link
        text = (head + f"✅ Filter: <code>{esc(', '.join(p['filters']))}</code>\n\n"
                "🔗 এবার <b>Watch Now</b> বাটনের লিংক দাও।")
        rows = []
        if p["post_link"]:
            rows.append([("🔗 পোস্টের লিংক ব্যবহার করো", f"a:uselink:{pid}")])
        rows.append([("⏭ Skip", f"a:skip:{pid}")])
        markup = kb(*rows)
    await context.bot.send_photo(owner, p["photo_id"], caption=text, parse_mode=ParseMode.HTML,
                                 reply_markup=markup)


async def goto(context, pid, status):
    db.update_pending(pid, status=status)
    await send_prompt(context, db.get_pending(pid))


def first_step(p):
    return "ask_filters"  # শুধু filter নাম চাওয়া হয়; নাম, টাইপ ও লিংক পোস্ট থেকেই আসে


async def advance(context, owner):
    if db.active(owner):
        return
    p = db.next_new(owner)
    if p:
        await goto(context, p["id"], first_step(p))


async def new_pending(context, owner, photo_id, caption, post_link, src_chat, src_msg):
    if db.source_seen(src_chat, src_msg):
        return False
    await queue_pending(context, owner, photo_id, caption, post_link, src_chat, src_msg)
    return True


async def queue_pending(context, owner, photo_id, caption, post_link, src_chat, src_msg):
    waiting = db.active(owner) is not None
    db.add_pending(owner, photo_id, caption, post_link, src_chat, src_msg)
    if waiting:
        n = db.count_waiting(owner)
        await context.bot.send_message(owner, f"🕒 নতুন পোস্ট queue তে যোগ হয়েছে ({n}টি অপেক্ষায়)।")
    else:
        await advance(context, owner)


async def close_others(context, p, by):
    """একজন owner filter দিলে বাকিদের কাছ থেকে ওই পোস্ট সরিয়ে দেয়।"""
    for other in db.other_pending(p):
        was_active = other["status"] != "new"
        db.update_pending(other["id"], status="skipped")
        if not was_active:
            continue
        try:
            await context.bot.send_message(
                other["owner"], f"✅ {summary(p)} — অন্য owner (<code>{by}</code>) যোগ করে দিয়েছে।",
                parse_mode=ParseMode.HTML)
            await advance(context, other["owner"])
        except Exception as e:
            log.warning("Owner %s কে জানানো যায়নি: %s", other["owner"], e)


def extract_link(msg):
    """WATCH & DOWNLOAD লেখার ভিতরের hyperlink (create link) অথবা URL বাটন থেকে লিংক নেয়।"""
    try:
        ents = msg.parse_caption_entities(["text_link"])
    except Exception:
        ents = {}
    other = None
    for e, text in ents.items():
        t = unicodedata.normalize("NFKC", text).upper()
        if "WATCH" in t or "DOWNLOAD" in t:
            return e.url
        if other is None and "SNAC" not in t and e.url.rstrip("/") != POWERED_URL.rstrip("/"):
            other = e.url
    if other:
        return other
    try:
        for row in msg.reply_markup.inline_keyboard:
            for b in row:
                if b.url:
                    return b.url
    except AttributeError:
        pass
    return None


def clean_link(text):
    t = text.strip()
    if t.startswith("t.me/"):
        t = "https://" + t
    return t if t.startswith(("http://", "https://", "tg://")) and " " not in t else None


async def finish(context, pid, link):
    p = db.get_pending(pid)
    if p["status"] in ("done", "skipped"):
        return
    aid = db.finish(pid, link)
    await close_others(context, p, p["owner"])
    await backup_to_group(context, aid)
    await context.bot.send_message(
        p["owner"],
        f"✅ <b>Saved!</b> ID: <code>{aid}</code>\n{summary(p)}\n"
        f"🔎 Filters: <code>{esc(', '.join(p['filters']))}</code>",
        parse_mode=ParseMode.HTML)
    await advance(context, p["owner"])


async def admin_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_admin(uid):
        return
    m = update.message
    p = db.active(uid)
    if not p:
        await m.reply_text("কোনো পেন্ডিং পোস্ট নেই। চ্যানেলে পোস্ট দাও বা পোস্ট forward করো।")
        return
    st, pid = p["status"], p["id"]
    if st == "ask_title":
        d = p["data"]; d["title"] = m.text.strip()
        db.update_pending(pid, data=d)
        await goto(context, pid, first_step(db.get_pending(pid)))
    elif st == "ask_type":
        await m.reply_text("উপরের বাটন থেকে Movie বা Season বেছে নাও।")
    elif st == "ask_filters":
        kws = split_filters(m.text)
        if not kws:
            await m.reply_text("কমপক্ষে একটা filter নাম দাও।")
            return
        db.update_pending(pid, filters=kws)
        if p["post_link"]:
            await finish(context, pid, p["post_link"])
        else:
            await goto(context, pid, "ask_link")
    elif st == "ask_link":
        link = clean_link(m.text)
        if not link:
            await m.reply_text("❌ সঠিক লিংক দাও (https:// দিয়ে শুরু)।")
            return
        await finish(context, pid, link)


async def admin_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin forwards (or sends) a post to the bot's inbox."""
    uid = update.effective_user.id
    m = update.message
    if not is_admin(uid) or not m.caption:
        return
    origin = getattr(m, "forward_origin", None)
    src_chat = getattr(getattr(origin, "chat", None), "id", None)
    src_msg = getattr(origin, "message_id", None)
    # backup group এর কপি forward করলে (Filters লাইন + বাটন থাকে) সরাসরি restore হয়
    link = extract_link(m)
    fm = re.search(r"Filters?\s*:\s*(.+)", m.caption)
    if fm and link:
        d = parse_caption(m.caption)
        if d.get("title") and d.get("type"):
            if not db.exists_same(d["title"], d.get("season"), d.get("movie"), link):
                aid = db.add_anime(d, m.photo[-1].file_id, link, None, None, split_filters(fm.group(1)))
                date = getattr(origin, "date", None)  # backup কপি যেদিন পাঠানো হয়েছিল
                db.set_created(aid, date.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") if date else None)
                await note_import(context, uid)
            return
    ok = await new_pending(context, uid, m.photo[-1].file_id, m.caption, link, src_chat, src_msg)
    if not ok:
        await m.reply_text("ℹ️ এই পোস্ট আগেই যোগ করা হয়েছে।")


async def channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.channel_post
    if not m or not m.photo or not m.caption or not ADMINS:
        return
    if not db.has_channel(m.chat_id):
        return
    if db.source_seen(m.chat_id, m.message_id):
        return
    link = extract_link(m)
    for owner in dict.fromkeys(ADMINS):  # সব owner পাবে
        try:
            await queue_pending(context, owner, m.photo[-1].file_id, m.caption,
                                link, m.chat_id, m.message_id)
        except Exception as e:  # যেমন: owner এখনো bot এ /start দেয়নি
            log.warning("Owner %s কে পাঠানো যায়নি: %s", owner, e)
            stuck = db.active(owner)
            if stuck and stuck["src_msg"] == m.message_id and stuck["src_chat"] == m.chat_id:
                db.update_pending(stuck["id"], status="new")  # পরে আবার পাঠানো যাবে


async def admin_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not is_admin(q.from_user.id):
        await q.answer("Admin only", show_alert=True)
        return
    _, act, pid, *rest = q.data.split(":")
    p = db.get_pending(int(pid))
    if not p or p["status"] in ("done", "skipped"):
        await q.answer("এটা আগেই শেষ হয়েছে")
        return
    await q.answer()
    try:
        await q.edit_message_reply_markup(None)
    except Exception:
        pass
    pid = p["id"]
    if act == "skip":
        db.update_pending(pid, status="skipped")
        await context.bot.send_message(p["owner"], "⏭ Skip করা হয়েছে।")
        await advance(context, p["owner"])
    elif act == "type":
        d = p["data"]; d["type"] = rest[0]
        if rest[0] == "movie" and not d.get("movie"):
            d["movie"] = "01"
        db.update_pending(pid, data=d)
        await goto(context, pid, "ask_filters")
    elif act == "reuse":
        old = db.find_by_title(p["data"].get("title"))
        db.update_pending(pid, filters=db.keywords_of(old["id"]))
        if p["post_link"]:
            await finish(context, pid, p["post_link"])
        else:
            await goto(context, pid, "ask_link")
    elif act == "uselink" and p["post_link"]:
        await finish(context, pid, p["post_link"])


# ───────────────────────── admin commands ─────────────────────────
def admin_only(fn):
    async def wrap(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user and is_admin(update.effective_user.id):
            await fn(update, context)
    return wrap


@admin_only
async def add_channel(update, context):
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await update.message.reply_text("Usage: /add_channel <channel_id>\nউদাহরণ: /add_channel -1001234567890")
        return
    cid = int(context.args[0])
    db.add_channel(cid)
    note = ""
    try:
        chat = await context.bot.get_chat(cid)
        note = f"\n📢 {chat.title}"
    except Exception:
        note = "\n⚠️ চ্যানেল চেক করতে পারিনি — bot কে ওই চ্যানেলে admin বানিয়েছ তো?"
    await update.message.reply_text(f"✅ Channel add হয়েছে: {cid}{note}")


@admin_only
async def remove_channel(update, context):
    if not context.args or not context.args[0].lstrip("-").isdigit():
        await update.message.reply_text("Usage: /remove_channel <channel_id>")
        return
    if int(context.args[0]) in PERM_CHANNELS:
        await update.message.reply_text("এটা পার্মানেন্ট চ্যানেল, বাদ দেওয়া যাবে না।")
        return
    db.remove_channel(int(context.args[0]))
    await update.message.reply_text("🗑 Channel বাদ দেওয়া হয়েছে।")


@admin_only
async def list_channels(update, context):
    ch = db.channels()
    await update.message.reply_text("📢 Channels:\n" + ("\n".join(map(str, ch)) if ch else "কোনোটা নেই"))


@admin_only
async def allow_group(update, context):
    if update.effective_chat.type == "private":
        await update.message.reply_text("এই কমান্ড গ্রুপে দাও।")
        return
    db.allow_group(update.effective_chat.id)
    await update.message.reply_text("✅ এই গ্রুপে Anime Search ও Suggest চালু হলো।")


@admin_only
async def disallow_group(update, context):
    if update.effective_chat.id in PERM_GROUPS:
        await update.message.reply_text("এটা পার্মানেন্ট গ্রুপ, বন্ধ করা যাবে না।")
        return
    db.disallow_group(update.effective_chat.id)
    await update.message.reply_text("🚫 এই গ্রুপে Anime Search বন্ধ করা হলো।")


@admin_only
async def list_anime(update, context):
    rows = db.list_anime(25)
    if not rows:
        await update.message.reply_text("ডাটাবেস খালি।")
        return
    lines = [f"<code>{r['id']}</code> • {esc(r['title'])}" +
             (f" (S{r['season']})" if r["season"] else " (Movie)" if r["type"] == "movie" else "")
             for r in rows]
    await update.message.reply_text(f"📚 মোট: {db.count()}\n\n" + "\n".join(lines) +
                                    "\n\nমুছতে: /delete <id>", parse_mode=ParseMode.HTML)


@admin_only
async def delete_anime(update, context):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /delete <id>")
        return
    n = db.delete_anime(int(context.args[0]))
    await update.message.reply_text("🗑 Deleted." if n else "এই ID পাইনি।")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user and is_admin(update.effective_user.id):
        await update.message.reply_text(
            "👑 <b>Admin Panel</b>\n\n"
            "/add_channel &lt;id&gt; — চ্যানেল যোগ\n/remove_channel &lt;id&gt;\n/channels — চ্যানেল লিস্ট\n"
            "/anime_filter_allow — (গ্রুপে) search চালু\n/anime_filter_disallow — (গ্রুপে) বন্ধ\n"
            "/list — সাম্প্রতিক anime\n/delete &lt;id&gt; — মুছুন\n"
            "/filter_off &lt;নাম&gt; — filter মুছুন\n/total — কতগুলো anime আছে\n/backup — backup ফাইল নাও\n/restore — backup ফাইল থেকে ফেরত\n"
            "/add_admin &lt;id&gt; — নতুন admin (owner)\n/remove_admin &lt;id&gt;\n/admins — admin লিস্ট\n"
            "/snac_backup_file_group — (গ্রুপে) নতুন anime এর কপি জমা হবে\n"
            "/snac_backup_file_group_off — (গ্রুপে) বন্ধ\n\n"
            "পোস্ট forward করলেও যোগ হবে।", parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


# ───────────────────────── help / request ─────────────────────────
HELP_TEXT = (
    "✨ <b>SNAC Anime Bot</b>\n\n"
    "<blockquote>🔍 <b>Search:</b> type an anime name, e.g. <code>Re:zero</code>\n"
    "💬 <b>Mention me:</b> with the anime name\n"
    "🎲 <b>Random:</b> <code>suggest</code>\n"
    "🆕 <b>New:</b> <code>suggest new</code>\n"
    "🎭 <b>Mood:</b> <code>suggest mood</code>\n"
    "📨 <b>Request:</b> <code>/request anime name</code></blockquote>")
_last_request = {}


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(HELP_TEXT, parse_mode=ParseMode.HTML)


async def request_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m, user = update.effective_message, update.effective_user
    if not m or not user:
        return
    if m.chat.type != "private" and not db.group_allowed(m.chat_id):
        return
    name = " ".join(context.args or [])[:100]
    if not name:
        await m.reply_text("Use it like this: <code>/request Re:zero</code>", parse_mode=ParseMode.HTML)
        return
    if time.time() - _last_request.get(user.id, 0) < 600:
        await m.reply_text("⏳ Please wait 10 minutes before your next request.")
        return
    sent = 0
    for owner in dict.fromkeys(ADMINS):
        try:
            await context.bot.send_message(
                owner, f"📨 <b>Anime Request</b>\n\n🎞 {esc(name)}\n👤 {esc(user.full_name)} "
                       f"(<code>{user.id}</code>)", parse_mode=ParseMode.HTML)
            sent += 1
        except Exception as e:
            log.warning("request %s কে পাঠানো যায়নি: %s", owner, e)
    if sent:
        _last_request[user.id] = time.time()
    await m.reply_text("✅ Request sent!" if sent else "😔 Couldn't send it right now, please try again later.")


# ───────────────────────── group search / suggest ─────────────────────────
def more_data(uid, mood):
    return f"more:{uid}:{mood.encode()[:30].decode(errors='ignore')}"


def mood_menu(uid):
    names = list(MOOD_NAMES)
    return kb(*[[(n.title(), f"mood:{uid}:{n}") for n in names[i:i + 3]] for i in range(0, len(names), 3)])


def pick_menu(results, uid):
    rows = []
    for a in results:
        tag = f"S{a['season']}" if a["season"] else "Movie" if a["type"] == "movie" else ""
        rows.append([(f"🎞 {a['title']} • {tag}".strip(" •"), f"pick:{a['id']}:{uid}")])
    return kb(*rows)


def new_menu(results, uid, page=0):
    """নতুন anime এর লিস্ট, প্রতি পাতায় ১০টা।"""
    pages = max(1, (len(results) + 9) // 10)
    page = max(0, min(page, pages - 1))
    rows = list(pick_menu(results[page * 10:page * 10 + 10], uid).inline_keyboard)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Back", callback_data=f"new:{uid}:{page - 1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton("Next ➡️", callback_data=f"new:{uid}:{page + 1}"))
    if nav:
        rows.append(nav)
    return InlineKeyboardMarkup(rows)


async def new_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, uid, page = q.data.split(":")
    if q.from_user.id != int(uid):
        await q.answer("Type suggest new to get your own list 🙂", show_alert=True)
        return
    await q.answer()
    try:
        await q.edit_message_reply_markup(new_menu(db.latest(), uid, int(page)))
    except Exception as e:
        log.warning("new list page: %s", e)


async def group_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m, chat = update.effective_message, update.effective_chat
    if not m or not m.text or not m.from_user or m.from_user.is_bot:
        return
    if not db.group_allowed(chat.id):
        return
    uid = m.from_user.id
    text, mentioned = m.text, False
    me = context.bot.username
    if me:
        text, hits = re.subn(rf"(?i)@{re.escape(me)}(?!\w)", " ", text)
        mentioned, text = hits > 0, text.strip()
    if mentioned and not norm(text):  # শুধু mention করলে
        if time.time() - _last_use.get(uid, 0) >= COOLDOWN:
            _last_use[uid] = time.time()
            await m.reply_text("👋 <b>Type an anime name and I'll send it to you!</b>\n"
                               "Example: <code>Re:zero</code>", parse_mode=ParseMode.HTML)
        return
    sug = parse_suggest(text)
    a, results = None, []
    if sug == "new":
        results = db.latest()
    elif sug is not None and sug != "mood":
        a = db.random_anime(sug)
    if sug is None or (sug not in ("", "new", "mood") and not a):
        results = db.search(text)
    if sug is None and not results and not mentioned:
        return
    now = time.time()
    if now - _last_use.get(uid, 0) < COOLDOWN:
        return
    _last_use[uid] = now

    if sug == "mood":
        await m.reply_text("🎭 <b>What's your mood?</b>", parse_mode=ParseMode.HTML,
                           reply_markup=mood_menu(uid))
    elif a:
        await send_card(context.bot, chat.id, a, m.message_id, more_data(uid, sug))
    elif sug == "new" and results:
        await m.reply_text(f"<b>🆕 New in the last 30 days ({len(results)}) 👇</b>", parse_mode=ParseMode.HTML,
                           reply_markup=new_menu(results, uid))
    elif sug == "new":
        await m.reply_text("<b>😊 No new anime added in the last 30 days.</b>", parse_mode=ParseMode.HTML)
    elif len(results) == 1:
        await send_card(context.bot, chat.id, results[0], m.message_id)
    elif results:
        await m.reply_text("<b>🔍 Multiple results found — pick one 👇</b>", parse_mode=ParseMode.HTML,
                           reply_markup=pick_menu(results, uid))
    else:
        await m.reply_text("<b>😔 Sorry, I couldn't find that. Try <code>suggest mood</code> or <code>/request name</code>.</b>",
                           parse_mode=ParseMode.HTML)


async def suggest_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """mood বাটন এবং 🎲 আরেকটা বাটন।"""
    q = update.callback_query
    kind, uid, mood = q.data.split(":", 2)
    if q.from_user.id != int(uid):
        await q.answer("Type suggest to get your own 🙂", show_alert=True)
        return
    if not db.group_allowed(q.message.chat_id):
        await q.answer()
        return
    a = db.random_anime(mood)
    if not a:
        await q.answer("Nothing found for this mood", show_alert=True)
        return
    await q.answer()
    more = more_data(uid, mood)
    if kind == "mood":
        await send_card(context.bot, q.message.chat_id, a, None, more)
        return
    try:  # একই মেসেজে বদলায়, গ্রুপ ভরে যায় না
        await q.edit_message_media(
            InputMediaPhoto(a["photo_id"], caption=build_caption(a, ICONS, POWERED_BY, POWERED_URL),
                            parse_mode=ParseMode.HTML), reply_markup=card_markup(a, more))
    except Exception as e:
        log.warning("আরেকটা দেখানো যায়নি: %s", e)


async def pick_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    _, aid, uid = q.data.split(":")
    if q.from_user.id != int(uid):
        await q.answer("This menu is for the user who searched 🙂", show_alert=True)
        return
    a = db.get_anime(int(aid))
    if not a:
        await q.answer("Not found")
        return
    await q.answer()
    reply_to = q.message.reply_to_message.message_id if q.message.reply_to_message else None
    await send_card(context.bot, q.message.chat_id, a, reply_to)
    try:
        await q.message.delete()
    except Exception:
        pass


# ───────────────────────── owner / total / admins ─────────────────────────
def owner_only(fn):
    async def wrap(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user and update.effective_user.id in ADMINS:
            await fn(update, context)
    return wrap


@admin_only
async def filter_off_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Usage: /filter_off <filter name>\nউদাহরণ: /filter_off Re:zero\n"
                                        "একাধিক হলে কমা দিয়ে: /filter_off Re : zero, Re zero, Re:zero")
        return
    await update.message.reply_text("🗑 " + do_filter_off(" ".join(context.args)))


@admin_only
async def total_cmd(update, context):
    s = db.stats()
    bg = db.get_setting(BD_KEY)
    await update.message.reply_text(
        "📊 <b>SNAC Anime Stats</b>\n\n"
        f"🎞 মোট anime: <b>{db.count()}</b>\n"
        f"🎬 Movie: <b>{s.get('movie', 0)}</b>\n"
        f"🍿 Season: <b>{s.get('season', 0)}</b>\n\n"
        f"📢 Channels: {len(db.channels())}\n"
        f"👥 Allowed groups: {len(db.groups())}\n"
        f"👑 Admins: {len(set(ADMINS) | EXTRA_ADMINS)}\n"
        f"💾 Backup group: {'✅ চালু' if bg else '❌ নেই'}",
        parse_mode=ParseMode.HTML)


@owner_only
async def add_admin_cmd(update, context):
    m = update.message
    uid = None
    if context.args and context.args[0].isdigit():
        uid = int(context.args[0])
    elif m.reply_to_message and m.reply_to_message.from_user:
        uid = m.reply_to_message.from_user.id
    if not uid:
        await m.reply_text("Usage: /add_admin <user_id>\nঅথবা তার মেসেজে reply করে /add_admin দাও।")
        return
    if uid in ADMINS:
        await m.reply_text("এই ব্যক্তি আগে থেকেই owner।")
        return
    db.add_admin(uid)
    EXTRA_ADMINS.add(uid)
    await m.reply_text(f"✅ নতুন admin যোগ হয়েছে: <code>{uid}</code>\nতাকে bot এ /start দিতে বলো।",
                       parse_mode=ParseMode.HTML)


@owner_only
async def remove_admin_cmd(update, context):
    m = update.message
    if not context.args or not context.args[0].isdigit():
        await m.reply_text("Usage: /remove_admin <user_id>")
        return
    uid = int(context.args[0])
    if uid in ADMINS:
        await m.reply_text("Owner কে বাদ দেওয়া যায় না।")
        return
    db.remove_admin(uid)
    EXTRA_ADMINS.discard(uid)
    await m.reply_text("🗑 Admin বাদ দেওয়া হয়েছে।")


@admin_only
async def admins_cmd(update, context):
    lines = [f"👑 <code>{u}</code> (owner)" for u in ADMINS] + [f"🛡 <code>{u}</code>" for u in sorted(EXTRA_ADMINS)]
    await update.message.reply_text("<b>Admins</b>\n\n" + "\n".join(lines), parse_mode=ParseMode.HTML)


# ───────────────────────── backup / restore ─────────────────────────
async def send_backup_file(bot, chat_id, caption):
    data = json.dumps(db.export_all(), ensure_ascii=False, indent=1).encode("utf-8")
    name = "snac_backup_" + datetime.now(timezone(timedelta(hours=6))).strftime("%Y%m%d_%H%M") + ".json"
    return await bot.send_document(chat_id, data, filename=name, caption=caption)


@admin_only
async def backup_cmd(update, context):
    if update.effective_chat.type != "private":
        await update.message.reply_text("Backup নিতে bot এর inbox এ /backup দাও।")
        return
    cap = f"💾 SNAC Backup • {db.count()} anime\nRestore করতে: /restore দিয়ে এই ফাইল পাঠাও।"
    await send_backup_file(context.bot, update.effective_chat.id, cap)
    gid = db.get_setting(BD_KEY)
    if gid:
        try:
            msg = await send_backup_file(context.bot, int(gid), cap)
            await pin_backup(context.bot, int(gid), msg)
        except Exception as e:
            log.warning("backup group file failed: %s", e)


@admin_only
async def restore_cmd(update, context):
    if update.effective_chat.type != "private":
        return
    context.bot_data.setdefault("restore", set()).add(update.effective_user.id)
    await update.message.reply_text(
        "♻️ <b>Restore চালু</b>\n\nএবার SNAC backup ফাইলটা (<code>snac_backup_...json</code>) এখানে "
        "পাঠাও বা forward করো। সব anime, channel, group ও admin ফিরে আসবে।\n\n"
        "💡 backup group এর anime কপিগুলো forward করলেও (এই কমান্ড ছাড়াই) restore হয়।",
        parse_mode=ParseMode.HTML)


async def admin_doc(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid, m = update.effective_user.id, update.message
    if not is_admin(uid):
        return
    if uid not in context.bot_data.get("restore", set()):
        await m.reply_text("Backup restore করতে আগে /restore লিখো, তারপর ফাইল পাঠাও।")
        return
    try:
        f = await m.document.get_file()
        data = json.loads(bytes(await f.download_as_bytearray()).decode("utf-8"))
        if not data.get("snac_backup"):
            raise ValueError("not a snac backup")
    except Exception:
        await m.reply_text("❌ এটা সঠিক SNAC backup ফাইল না।")
        return
    added, skipped = db.import_all(data)
    EXTRA_ADMINS.update(db.admins())
    seed()
    context.bot_data["restore"].discard(uid)
    await m.reply_text(f"✅ <b>Restore সম্পন্ন!</b>\n\n➕ নতুন যোগ: {added}\n⏭ আগে থেকেই ছিল: {skipped}\n"
                       f"🎞 মোট এখন: {db.count()}", parse_mode=ParseMode.HTML)


async def note_import(context, uid):
    """একসাথে অনেক কপি forward করলে প্রতিটার আলাদা reply না দিয়ে শেষে একটা summary দেয়।"""
    bd = context.bot_data
    bd["imp"] = bd.get("imp", 0) + 1
    bd["imp_stamp"] = time.time()
    if bd.get("imp_task"):
        return

    async def run():
        while time.time() - bd["imp_stamp"] < 4:
            await asyncio.sleep(1)
        n, bd["imp"], bd["imp_task"] = bd["imp"], 0, None
        await context.bot.send_message(uid, f"♻️ {n}টি anime restore হয়েছে। মোট এখন: {db.count()}")

    bd["imp_task"] = asyncio.create_task(run())


async def backup_to_group(context, aid):
    """নতুন anime যোগ হলে backup group এ তার কপি জমা রাখে।"""
    gid = db.get_setting(BD_KEY)
    if not gid:
        return
    a = db.get_anime(aid)
    cap = build_caption(a, ICONS, "")[:880] + f"\n\n🔎 Filters: {esc(', '.join(db.keywords_of(aid)))}"
    try:
        await context.bot.send_photo(
            int(gid), a["photo_id"], caption=cap[:1024], parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(WATCH, url=a["link"])]]))
    except Exception as e:
        log.warning("backup group copy failed: %s", e)


@admin_only
async def backup_group_on(update, context):
    if update.effective_chat.type == "private":
        await update.message.reply_text("এই কমান্ড backup গ্রুপে দাও।")
        return
    db.set_setting(BD_KEY, update.effective_chat.id)
    await update.message.reply_text(
        "💾 <b>Backup group চালু!</b>\nএখন থেকে নতুন যে anime যোগ হবে তার কপি এখানে জমা হবে।\n\n"
        "ডাটা হারিয়ে গেলে এই গ্রুপের মেসেজগুলো select করে bot এর inbox এ forward করলেই সব ফিরে আসবে।",
        parse_mode=ParseMode.HTML)


@admin_only
async def backup_group_off(update, context):
    db.del_setting(BD_KEY)
    await update.message.reply_text("🚫 Backup group বন্ধ করা হলো।")


async def pin_backup(bot, chat_id, msg):
    """backup ফাইল গ্রুপে pin করে (আগেরটা unpin হয়)। Bot এর pin করার admin অধিকার লাগবে।"""
    try:
        old = db.get_setting(f"pin_{chat_id}")
        if old:
            try:
                await bot.unpin_chat_message(chat_id, message_id=int(old))
            except Exception:
                pass
        await bot.pin_chat_message(chat_id, msg.message_id, disable_notification=True)
        db.set_setting(f"pin_{chat_id}", msg.message_id)
    except Exception as e:
        log.warning("pin failed: %s", e)


async def gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ওয়েবসাইট থেকে bot বন্ধ থাকলে সব আপডেট থামিয়ে দেয়।"""
    if not STATE["on"]:
        raise ApplicationHandlerStop


async def auto_backup_loop(app):
    """প্রতি ৬ ঘণ্টায় backup ফাইল backup group এ পাঠায় (গ্রুপ না থাকলে owner কে)।"""
    await asyncio.sleep(30)
    while True:
        try:
            last = float(db.get_setting("last_backup") or 0)
            if time.time() - last >= BACKUP_EVERY and db.count() > 0 and STATE["on"]:
                gid = db.get_setting(BD_KEY)
                target = int(gid) if gid else ADMINS[0]
                msg = await send_backup_file(app.bot, target, f"Auto Backup (প্রতি ৬ ঘণ্টা) • {db.count()} anime")
                await pin_backup(app.bot, target, msg)
                db.set_setting("last_backup", int(time.time()))
                log.info("Auto backup sent to %s", target)
        except Exception as e:
            log.warning("auto backup failed: %s", e)
        await asyncio.sleep(300)


async def post_init(app):
    app.bot_data["auto_backup"] = asyncio.create_task(auto_backup_loop(app))
    try:
        await app.bot.set_my_commands([BotCommand("start", "Start"), BotCommand("help", "Help"),
                                       BotCommand("request", "Request an anime")])
    except Exception as e:
        log.warning("command menu সেট হয়নি: %s", e)


def main():
    if not TOKEN or not ADMINS:
        raise SystemExit("BOT_TOKEN আর ADMIN_IDS সেট করো (.env ফাইলে)।")
    keep_alive()
    app = Application.builder().token(TOKEN).post_init(post_init).build()
    app.add_handler(TypeHandler(Update, gate), group=-1)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("request", request_cmd))
    app.add_handler(CommandHandler("add_channel", add_channel))
    app.add_handler(CommandHandler("remove_channel", remove_channel))
    app.add_handler(CommandHandler("channels", list_channels))
    app.add_handler(CommandHandler("anime_filter_allow", allow_group, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("anime_filter_disallow", disallow_group, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("list", list_anime))
    app.add_handler(CommandHandler("delete", delete_anime))
    app.add_handler(CommandHandler(["total", "stats"], total_cmd))
    app.add_handler(CommandHandler("filter_off", filter_off_cmd))
    app.add_handler(CommandHandler("add_admin", add_admin_cmd))
    app.add_handler(CommandHandler("remove_admin", remove_admin_cmd))
    app.add_handler(CommandHandler("admins", admins_cmd))
    app.add_handler(CommandHandler("backup", backup_cmd))
    app.add_handler(CommandHandler("restore", restore_cmd))
    app.add_handler(CommandHandler("snac_backup_file_group", backup_group_on, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("snac_backup_file_group_off", backup_group_off, filters=filters.ChatType.GROUPS))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.Document.ALL, admin_doc))
    app.add_handler(CallbackQueryHandler(admin_cb, pattern=r"^a:"))
    app.add_handler(CallbackQueryHandler(pick_cb, pattern=r"^pick:"))
    app.add_handler(CallbackQueryHandler(new_cb, pattern=r"^new:"))
    app.add_handler(CallbackQueryHandler(suggest_cb, pattern=r"^(mood|more):"))
    app.add_handler(MessageHandler(filters.UpdateType.CHANNEL_POST & filters.PHOTO, channel_post))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.PHOTO, admin_photo))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, admin_text))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND, group_text))
    log.info("Bot started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
