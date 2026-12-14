import html
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import games  # noqa: F401  (регистрирует команды)
import moderation
import social  # noqa: F401
from core import ANONYMOUS_ADMIN, COMMANDS, Ctx, command, link
from db import DB
from tg import Telegram, TelegramError

HELP = """<b>Команды</b> (слэш не обязателен)

<b>Модерация</b> (ответом): мут 10м, размут, бан, разбан, кик, варн, снятьварн, удалить, закреп
<b>Настройки</b>: +приветствие Привет, {name}! · +правила текст · правила · антиспам вкл/выкл · антиссылки вкл/выкл · +заметка имя текст · заметка имя
<b>Статистика</b>: профиль, топ, топреп, топмонет, + или -реп
<b>Браки</b>: брак, да, нет, развод, браки
<b>РП</b> (ответом): обнять, поцеловать, погладить, ударить, укусить, пнуть, покормить, пожать, похвалить, ткнуть, разбудить, пятюня
<b>Монеты</b>: бонус, ферма, баланс, передать 50, казино 20, дуэль 20, принять
<b>Игры</b>: угадайка, число 50, кнб камень, кубик, дартс, баскет, футбол, боулинг, слоты, монетка
<b>Разное</b>: шар, кто, шанс, выбери А или Б, рандом 1 10, анекдот"""

# команды, после которых может идти текст; остальные срабатывают только
# отдельным сообщением, чтобы обычные фразы («да ладно») не вызывали бота
TAKES_ARGS = {"мут", "mute", "+приветствие", "+правила", "антиспам", "антиссылки", "+заметка",
              "заметка", "передать", "казино", "дуэль", "кнб", "число", "шар", "кто", "шанс",
              "выбери", "рандом"} | set(social.RP)

flood = defaultdict(lambda: deque(maxlen=7))


@command("помощь", "команды", "help", "start")
def help_(ctx):
    ctx.say(HELP)


def parse(text, username):
    slash = text.startswith("/")
    head, *rest = text.lstrip("/").split(maxsplit=1) or [""]
    args = rest[0].strip() if rest else ""
    head, _, mention = head.partition("@")
    if mention and mention.lower() != username.lower():
        return None
    head = head.lower()
    if head == "кто" and args.lower() == "я":
        return "кто я", ""
    if head not in COMMANDS or (args and not slash and head not in TAKES_ARGS):
        return None
    return head, args


def guard(ctx, text):
    """Антиспам и антиссылки. True, если сообщение обработано как нарушение."""
    row = ctx.db.one("SELECT antispam,antilink FROM settings WHERE chat_id=?", (ctx.chat,))
    antispam, antilink = row or (1, 0)
    if ctx.uid == ANONYMOUS_ADMIN or ctx.user.get("is_bot") or ctx.msg.get("sender_chat"):
        return False
    entities = ctx.msg.get("entities", []) + ctx.msg.get("caption_entities", [])
    has_link = any(e["type"] in ("url", "text_link") for e in entities) or re.search(r"t\.me/", text)
    if antilink and has_link and not ctx.is_admin():
        ctx.tg.call("deleteMessage", chat_id=ctx.chat, message_id=ctx.msg["message_id"])
        return True
    if antispam and not ctx.msg.get("media_group_id"):
        times = flood[(ctx.chat, ctx.uid)]
        times.append(time.time())
        if len(times) == times.maxlen and times[-1] - times[0] < 5:
            times.clear()
            if not ctx.is_admin():
                moderation.restrict(ctx, ctx.uid, 300)
                ctx.say(f"🚫 {ctx.me}: мут на 5 минут за флуд.")
                return True
    return False


def handle(tg, db, update, username):
    msg = update.get("message")
    if not msg or "from" not in msg:
        return
    if msg["chat"]["type"] not in ("group", "supergroup"):
        if msg.get("text", "").startswith(("/start", "/help")):
            Ctx(tg, db, msg).say(HELP + "\n\nДобавь меня в группу и сделай администратором.")
        return
    ctx = Ctx(tg, db, msg)
    if msg.get("new_chat_members"):
        row = db.one("SELECT welcome FROM settings WHERE chat_id=?", (ctx.chat,))
        for user in msg["new_chat_members"]:
            if not user.get("is_bot"):
                ctx.ensure(user)
                template = html.escape(row[0] if row and row[0] else "Привет, {name}!")
                ctx.say(template.replace("{name}", link(user["id"], user.get("first_name"))))
        return
    ctx.ensure(ctx.user)
    ctx.add("msgs", 1)
    text = msg.get("text") or msg.get("caption") or ""
    if guard(ctx, text):
        return
    parsed = parse(msg.get("text", "").strip(), username)
    if not parsed:
        return
    ctx.cmd, ctx.args = parsed
    try:
        COMMANDS[ctx.cmd](ctx)
    except TelegramError as e:
        logging.warning("%s: %s", ctx.cmd, e)
        ctx.say(f"Не получилось. Проверь мои права админа.\n<code>{html.escape(str(e))}</code>")


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.do_HEAD()
        self.wfile.write(b"ok")

    def do_HEAD(self):  # бесплатный UptimeRobot шлёт HEAD
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Health)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tg = Telegram(os.environ["BOT_TOKEN"])
    db = DB()
    username = tg.call("getMe")["username"]
    logging.info("Запущен @%s", username)
    offset = 0
    while True:
        try:
            updates = tg.call("getUpdates", offset=offset, timeout=50, allowed_updates=["message"])
        except TelegramError as e:
            logging.warning("getUpdates: %s", e)
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                handle(tg, db, update, username)
            except Exception:
                logging.exception("Ошибка в обновлении %s", update["update_id"])


if __name__ == "__main__":
    main()
