"""Anime Search Bot for Telegram (python-telegram-bot v21)."""
import logging
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from core import (DB, build_caption, esc, load_env, norm, parse_suggest,
                  split_filters)

load_env()
TOKEN = os.environ.get("BOT_TOKEN", "")
ADMINS = [int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x]
POWERED_BY = os.environ.get("POWERED_BY", "SNAC Hindi Dub Anime")
ICONS = os.environ.get("PREMIUM_ICONS", "1") != "0"
COOLDOWN = float(os.environ.get("COOLDOWN_SECONDS", "3"))

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("anime-bot")
db = DB(os.environ.get("DB_PATH", "anime.db"), os.environ.get("DATABASE_URL"))
_last_use = {}


# ───────────────────────── keep-alive web server (Render free) ─────────────────────────
class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Anime bot is running")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def keep_alive():
    """Render Web Service এ port খোলা রাখে, আর নিজেকে ping করে যাতে ঘুমিয়ে না পড়ে।"""
    port = int(os.environ.get("PORT", "10000"))
    threading.Thread(target=HTTPServer(("0.0.0.0", port), Health).serve_forever, daemon=True).start()
    url = os.environ.get("RENDER_EXTERNAL_URL")
    if url:
        def ping():
            while True:
                time.sleep(600)
                try:
                    urllib.request.urlopen(url, timeout=20).read()
                except Exception:
                    pass
        threading.Thread(target=ping, daemon=True).start()
    log.info("Health server on port %s", port)


def is_admin(uid):
    return uid in ADMINS


def kb(*rows):
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in r] for r in rows])


# ───────────────────────── card sender ─────────────────────────
async def send_card(bot, chat_id, a, reply_to=None):
    markup = InlineKeyboardMarkup([[InlineKeyboardButton("📥 Watch Now", url=a["link"])]])
    await bot.send_photo(
        chat_id, a["photo_id"], caption=build_caption(a, ICONS, POWERED_BY),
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
        text = (head + "🔎 <b>Filter নাম</b> দাও (কমা দিয়ে আলাদা করে)\n"
                "উদাহরণ: <code>Dr, dr stone, stone</code>")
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
    d = p["data"]
    if not d.get("title"):
        return "ask_title"
    if not d.get("type"):
        return "ask_type"
    return "ask_filters"


async def advance(context, owner):
    if db.active(owner):
        return
    p = db.next_new(owner)
    if p:
        await goto(context, p["id"], first_step(p))


async def new_pending(context, owner, photo_id, caption, post_link, src_chat, src_msg):
    if db.source_seen(src_chat, src_msg):
        return False
    waiting = db.active(owner) is not None
    db.add_pending(owner, photo_id, caption, post_link, src_chat, src_msg)
    if waiting:
        n = db.count_waiting(owner)
        await context.bot.send_message(owner, f"🕒 নতুন পোস্ট queue তে যোগ হয়েছে ({n}টি অপেক্ষায়)।")
    else:
        await advance(context, owner)
    return True


def extract_link(msg):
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
    aid = db.finish(pid, link)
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
    ok = await new_pending(context, uid, m.photo[-1].file_id, m.caption, extract_link(m), src_chat, src_msg)
    if not ok:
        await m.reply_text("ℹ️ এই পোস্ট আগেই যোগ করা হয়েছে।")


async def channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = update.channel_post
    if not m or not m.photo or not m.caption or not ADMINS:
        return
    if not db.has_channel(m.chat_id):
        return
    await new_pending(context, ADMINS[0], m.photo[-1].file_id, m.caption,
                      extract_link(m), m.chat_id, m.message_id)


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
            "/list — সাম্প্রতিক anime\n/delete &lt;id&gt; — মুছুন\n\n"
            "পোস্ট forward করলেও যোগ হবে।", parse_mode=ParseMode.HTML)
    else:
        await update.message.reply_text("✨ Anime Search Bot — আমাকে অনুমোদিত গ্রুপে anime এর নাম লিখে সার্চ করো।")


# ───────────────────────── group search / suggest ─────────────────────────
async def group_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m, chat = update.effective_message, update.effective_chat
    if not m or not m.text or not m.from_user or m.from_user.is_bot:
        return
    if not db.group_allowed(chat.id) or len(m.text) > 80:
        return
    sug = parse_suggest(m.text)
    results = [] if sug is not None else db.search(m.text)
    if sug is None and not results:
        return
    now = time.time()
    if now - _last_use.get(m.from_user.id, 0) < COOLDOWN:
        return
    _last_use[m.from_user.id] = now

    if sug is not None:
        a = db.random_anime(sug)
        if not a:
            await m.reply_text("😔 এই genre এ কিছু পাওয়া যায়নি।" if sug else "😔 ডাটাবেসে এখনো কিছু নেই।")
            return
        await send_card(context.bot, chat.id, a, m.message_id)
    elif len(results) == 1:
        await send_card(context.bot, chat.id, results[0], m.message_id)
    else:
        rows = []
        for a in results:
            tag = f"S{a['season']}" if a["season"] else "Movie" if a["type"] == "movie" else ""
            rows.append([(f"🎞 {a['title']} • {tag}".strip(" •"), f"pick:{a['id']}:{m.from_user.id}")])
        await m.reply_text("🔍 <b>Multiple results found</b> — pick one 👇", parse_mode=ParseMode.HTML,
                           reply_markup=kb(*rows))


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


def main():
    if not TOKEN or not ADMINS:
        raise SystemExit("BOT_TOKEN আর ADMIN_IDS সেট করো (.env ফাইলে)।")
    keep_alive()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("add_channel", add_channel))
    app.add_handler(CommandHandler("remove_channel", remove_channel))
    app.add_handler(CommandHandler("channels", list_channels))
    app.add_handler(CommandHandler("anime_filter_allow", allow_group, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("anime_filter_disallow", disallow_group, filters=filters.ChatType.GROUPS))
    app.add_handler(CommandHandler("list", list_anime))
    app.add_handler(CommandHandler("delete", delete_anime))
    app.add_handler(CallbackQueryHandler(admin_cb, pattern=r"^a:"))
    app.add_handler(CallbackQueryHandler(pick_cb, pattern=r"^pick:"))
    app.add_handler(MessageHandler(filters.UpdateType.CHANNEL_POST & filters.PHOTO, channel_post))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.PHOTO, admin_photo))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, admin_text))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.TEXT & ~filters.COMMAND, group_text))
    log.info("Bot started")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
