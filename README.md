# Anime Search Bot

## ১. ফ্রি ডাটাবেস (Neon Postgres) নাও
Render ফ্রি তে ফাইল মুছে যায়, তাই ডাটা রাখতে বাইরের ডাটাবেস লাগবে।
1. neon.tech এ ফ্রি অ্যাকাউন্ট খোলো, একটা Project বানাও
2. Dashboard এ **Connection string** কপি করো (দেখতে `postgresql://user:pass@host/db?sslmode=require`)
3. এটাই তোমার `DATABASE_URL`

## ২. GitHub এ আপলোড
`bot.py`, `core.py`, `requirements.txt` repo তে রাখো। `.env` আপলোড করবে না।

## ৩. Render এ Web Service
New → **Web Service** → repo কানেক্ট → Instance Type: **Free**
- Build Command: `pip install -r requirements.txt`
- Start Command: `python bot.py`
- Environment Variables:
  - `BOT_TOKEN`, `ADMIN_IDS`, `DATABASE_URL`
  - `POWERED_BY` = `SNAC Hindi Dub Anime`
  - `PREMIUM_ICONS` = `0` (ইমোজি না চাইলে)
  - `PYTHON_VERSION` = `3.12.7`

## ৪. ঘুমিয়ে পড়া ঠেকানো
Render ফ্রি সার্ভিস ১৫ মিনিট কেউ না ডাকলে ঘুমায়। বট নিজেই নিজেকে ping করে, তবু নিশ্চিত থাকতে:
uptimerobot.com এ ফ্রি অ্যাকাউন্ট → New Monitor → HTTP(s) → তোমার Render URL (`https://xxx.onrender.com`) → ৫ মিনিট interval।

## ৫. BotFather ও টেলিগ্রাম
- BotFather → Bot Settings → **Group Privacy → Turn off**
- Bot কে চ্যানেলে **admin** বানাও
- inbox এ `/add_channel -100xxxxxxxxxx`, গ্রুপে `/anime_filter_allow`

## ব্যবহার
| কাজ | কীভাবে |
|---|---|
| anime যোগ | allowed চ্যানেলে পোস্ট দাও, বা পোস্ট bot কে forward করো |
| তারপর | bot inbox এ filter নাম (কমা দিয়ে) → Watch Now লিংক চাইবে |
| সার্চ | গ্রুপে anime এর নাম বা filter লেখো |
| Suggest | `suggest`, `suggest me` → random; `suggest action` → genre থেকে random |
| অন্যান্য | `/list`, `/delete <id>`, `/channels`, `/remove_channel <id>`, `/anime_filter_disallow` |

## লোকাল (Termux) এ চালাতে
`DATABASE_URL` ফাঁকা রাখলে SQLite (`anime.db`) ব্যবহার হবে, আর `python bot.py` দিলেই চলবে।
