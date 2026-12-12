import os
import logging
from collections import Counter
from datetime import datetime, timezone

import httpx
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=os.getenv("LOG_LEVEL", "INFO"),
)
log = logging.getLogger("dragon-tiger-bot")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
FEED_URL = os.getenv("AUTHORIZED_FEED_URL", "").strip()
FEED_API_KEY = os.getenv("AUTHORIZED_FEED_API_KEY", "").strip()
FEED_INTERVAL = max(10, int(os.getenv("FEED_INTERVAL_SECONDS", "30")))
MAX_HISTORY = max(20, int(os.getenv("MAX_HISTORY", "500")))
# Expected JSON from the authorized provider:
# {"results":[{"id":"round-123","result":"Dragon","timestamp":"2026-12-13T00:00:00Z"}]}
# A top-level list of the same objects is also accepted.

history = []
seen_ids = set()


def normalize_result(value):
    if not isinstance(value, str):
        return None
    v = value.strip().lower()
    if v in ("d", "dragon"):
        return "Dragon"
    if v in ("t", "tiger"):
        return "Tiger"
    if v in ("tie", "x", "draw"):
        return "Tie"
    return None


async def fetch_authorized_results():
    if not FEED_URL:
        return []
    headers = {"Accept": "application/json"}
    if FEED_API_KEY:
        headers["Authorization"] = f"Bearer {FEED_API_KEY}"
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(FEED_URL, headers=headers)
        response.raise_for_status()
        payload = response.json()

    rows = payload if isinstance(payload, list) else payload.get("results", [])
    if not isinstance(rows, list):
        raise ValueError("Feed JSON must be a list or contain a 'results' list.")

    fresh = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        result = normalize_result(row.get("result") or row.get("winner") or row.get("outcome"))
        if not result:
            continue
        raw_id = row.get("id") or row.get("round_id")
        timestamp = row.get("timestamp") or row.get("time") or ""
        # If provider omits IDs, derive a stable-ish key from timestamp/result.
        item_id = str(raw_id or f"{timestamp}:{result}")
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)
        fresh.append({
            "id": item_id,
            "result": result,
            "timestamp": str(timestamp),
        })
    return fresh


async def poll_feed(context: ContextTypes.DEFAULT_TYPE):
    if not FEED_URL:
        return
    try:
        fresh = await fetch_authorized_results()
        if fresh:
            history.extend(fresh)
            del history[:-MAX_HISTORY]
            log.info("Imported %s new authorized feed results.", len(fresh))
    except Exception:
        log.exception("Authorized feed polling failed")


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Analyze results", callback_data="analyze"),
         InlineKeyboardButton("Statistics", callback_data="stats")],
        [InlineKeyboardButton("Recent history", callback_data="history"),
         InlineKeyboardButton("Feed status", callback_data="feed")],
    ])


def summary_text(limit=100):
    rows = history[-limit:]
    if not rows:
        return "Wala pang results na na-import. I-configure muna ang authorized feed sa Render environment variables."
    counts = Counter(x["result"] for x in rows)
    total = len(rows)
    lines = [f"Records analyzed: {total}"]
    for name in ("Dragon", "Tiger", "Tie"):
        count = counts[name]
        lines.append(f"{name}: {count} ({count / total * 100:.1f}%)")
    lines.append("\nDescriptive statistics lamang ito; hindi nito nahuhulaan o ginagarantiyahan ang susunod na result.")
    return "\n".join(lines)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "DRAGON vs TIGER ANALYZER\n\n"
        "Nagbabasa ito ng results mula sa authorized data feed na ikokonekta mo.\n"
        "Hindi ito nagbibigay ng guaranteed prediction.\n\n"
        "Commands: /analyze /stats /history /feed",
        reply_markup=main_menu(),
    )


async def analyze(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(summary_text(100))


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(summary_text(500))


async def history_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = history[-15:]
    if not rows:
        await update.message.reply_text("Wala pang imported results.")
        return
    lines = ["HULING RESULTS"]
    for item in rows:
        stamp = item.get("timestamp") or "time unavailable"
        lines.append(f"{stamp} — {item['result']}")
    await update.message.reply_text("\n".join(lines))


async def feed_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not FEED_URL:
        msg = "Feed: NOT CONFIGURED\nIlagay ang AUTHORIZED_FEED_URL at optional AUTHORIZED_FEED_API_KEY sa Render."
    else:
        msg = f"Feed: CONFIGURED\nPolling interval: {FEED_INTERVAL}s\nImported records: {len(history)}"
    await update.message.reply_text(msg)


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "analyze":
        msg = summary_text(100)
    elif query.data == "stats":
        msg = summary_text(500)
    elif query.data == "history":
        rows = history[-15:]
        msg = "HULING RESULTS\n" + ("\n".join(
            f"{x.get('timestamp') or 'time unavailable'} — {x['result']}" for x in rows
        ) if rows else "Wala pang imported results.")
    else:
        msg = ("Feed: CONFIGURED" if FEED_URL else "Feed: NOT CONFIGURED")
        msg += f"\nImported records: {len(history)}"
    await query.edit_message_text(msg, reply_markup=main_menu())


async def post_init(application: Application):
    if FEED_URL:
        application.job_queue.run_repeating(
            poll_feed, interval=FEED_INTERVAL, first=1, name="authorized-feed-poller"
        )
    else:
        log.warning("AUTHORIZED_FEED_URL is empty; feed polling is disabled.")


def run():
    if not BOT_TOKEN:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN environment variable.")
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("analyze", analyze))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("history", history_cmd))
    app.add_handler(CommandHandler("feed", feed_status))
    app.add_handler(CallbackQueryHandler(buttons))
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    run()
