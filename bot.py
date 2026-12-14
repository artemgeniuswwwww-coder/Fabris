import html
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import games  # noqa: F401  (регистрирует команды)
import moderation
import ranks  # noqa: F401
import social
import triggers
from core import ANONYMOUS_ADMIN, COMMANDS, MENTION, RANKS, Ctx, command, link
from db import DB
from tg import Telegram, TelegramError

HELP = """<b>Команды</b> (можно с / или . или без)

<b>Модерация</b> (ответом или с @ником): мут 10м, размут, бан, разбан, кик, варн, снятьварн; ответом: удалить, закреп
<b>Ранги</b>: ранг @ник 2, ранги, доступ, доступ мут 2
<b>Триггеры</b>: +триггер мут 30м слово, -триггер слово, триггеры
<b>Настройки</b>: +приветствие Привет, {name}! · +правила текст · правила · антиспам вкл/выкл · антиссылки вкл/выкл · +заметка имя текст · заметка имя
<b>Статистика</b>: профиль / кто я, +описание текст, топ, топреп, топмонет, + или -реп
<b>Браки</b>: брак, да, нет, развод, браки
<b>РП</b>: рп (список), +рп слово эмодзи действие, -рп слово
<b>Монеты</b>: бонус, ферма, рыбалка, баланс, передать 50
<b>На ставку</b>: казино 20, кости 20, блэкджек 20, ставка 20 красное, дуэль 20
<b>Игры</b>: рулетка, викторина, анаграмма, пример, виселица, быки, угадайка, кнб камень, кубик, дартс, баскет, футбол, боулинг, слоты, монетка
<b>Разное</b>: шар, кто, шанс, выбери А или Б, рандом 1 10, анекдот"""

# команды, после которых может идти текст; остальные срабатывают только
# отдельным сообщением, чтобы обычные фразы («да ладно») не вызывали бота
TAKES_ARGS = {"мут", "mute", "+приветствие", "+правила", "антиспам", "антиссылки", "+заметка", "+описание",
              "заметка", "передать", "казино", "дуэль", "кнб", "число", "шар", "кто", "шанс",
              "выбери", "рандом", "+триггер", "-триггер", "+рп", "-рп", "ранг", "повысить",
              "доступ", "ставка", "кости", "блэкджек", "21", "ответ", "буква", "код",
              "мут", "mute"} | set(social.RP)

flood = defaultdict(lambda: deque(maxlen=7))


@command("помощь", "команды", "help", "start")
def help_(ctx):
    ctx.say(HELP)


LATIN = {"а":"a", "б":"b", "в":"v", "г":"g", "д":"d", "е":"e", "ё":"yo",
         "ж":"zh", "з":"z", "и":"i", "й":"y", "к":"k", "л":"l", "м":"m",
         "н":"n", "о":"o", "п":"p", "р":"r", "с":"s", "т":"t", "у":"u",
         "ф":"f", "х":"kh", "ц":"ts", "ч":"ch", "ш":"sh", "щ":"shch",
         "ъ":"", "ы":"y", "ь":"", "э":"e", "ю":"yu", "я":"ya"}


def slash_name(name):
    value = "".join(LATIN.get(ch, ch) for ch in name.lower().replace("ё", "е"))
    value = re.sub(r"[^a-z0-9_]+", "_", value).strip("_")
    return value[:32] if value and value[0].isalpha() else "cmd_" + value[:27]


def register_slash_commands(tg):
    commands, aliases = [], {}
    for key, func in COMMANDS.items():
        if key != func.key:
            continue
        alias = slash_name(key)
        if not alias or alias in aliases:
            continue
        aliases[alias] = key
        commands.append({"command": alias, "description": ("Команда: " + key)[:256]})
    tg.call("setMyCommands", commands=commands[:100])
    return aliases


def parse(msg, username, aliases=None):
    text = msg.get("text", "").strip()
    prefixed = text.startswith(("/", "."))
    body = text.lstrip("/.").strip()
    if not body:
        return None
    whole = body.lower().replace("ё", "е")
    if whole in COMMANDS:
        return whole, ""
    head, *rest = body.split(maxsplit=1)
    args = rest[0].strip() if rest else ""
    head, _, mention = head.partition("@")
    if mention and mention.lower() != username.lower():
        return None
    head = head.lower().replace("ё", "е")
    head = (aliases or {}).get(head, head)
    if head not in COMMANDS:
        return None
    if args and not prefixed and head not in TAKES_ARGS:
        pointed = MENTION.match(args) or any(e["type"] == "text_mention" for e in msg.get("entities", []))
        if not (COMMANDS[head].target and pointed):
            return None
    return head, args


def find_command(ctx, username, aliases=None):
    parsed = parse(ctx.msg, username, aliases)
    if parsed:
        ctx.cmd, ctx.args = parsed
        return COMMANDS[ctx.cmd]
    text = ctx.msg.get("text", "").strip().lstrip("/.").strip()
    pointed = ctx.target or "@" in text or any(e["type"] == "text_mention" for e in ctx.msg.get("entities", []))
    if text and pointed:  # своё РП-действие чата
        head, *rest = text.split(maxsplit=1)
        head = head.lower().replace("ё", "е")
        if social.custom_rp(ctx, head):
            ctx.cmd, ctx.args = head, rest[0] if rest else ""
            return social.roleplay


def exempt(ctx):
    """Админы и люди с рангом не попадают под автонаказания."""
    sender = ctx.msg.get("sender_chat")
    if sender:  # анонимный админ или пост от канала
        return True
    return ctx.user.get("is_bot") or ctx.member(ctx.uid)["status"] in ("creator", "administrator") \
        or ctx.stored_rank(ctx.uid) > 0


def delete_message(ctx):
    try:
        ctx.tg.call("deleteMessage", chat_id=ctx.chat, message_id=ctx.msg["message_id"])
    except TelegramError as e:
        logging.warning("deleteMessage: %s", e)


def guard(ctx, text, edited=False):
    """Триггеры, антиссылки и антиспам. True, если сообщение оказалось нарушением."""
    row = ctx.db.one("SELECT antispam,antilink FROM settings WHERE chat_id=?", (ctx.chat,))
    antispam, antilink = row or (1, 0)
    hit = triggers.find(ctx, text)
    if hit and not exempt(ctx):
        delete_message(ctx)
        action, seconds = hit
        if action != "удалить":
            ctx.say(moderation.punish(ctx, ctx.user, action, seconds))
        return True
    entities = ctx.msg.get("entities", []) + ctx.msg.get("caption_entities", [])
    has_link = any(e["type"] in ("url", "text_link") for e in entities) or re.search(r"t\.me/", text)
    if antilink and has_link and not exempt(ctx):
        delete_message(ctx)
        return True
    if antispam and not edited and not ctx.msg.get("media_group_id"):
        times = flood[(ctx.chat, ctx.uid)]
        times.append(time.time())
        if len(times) == times.maxlen and times[-1] - times[0] < 5:
            times.clear()
            if not exempt(ctx):
                moderation.restrict(ctx, ctx.uid, 300)
                ctx.say(f"🚫 {ctx.me}: мут на 5 минут за флуд.")
                return True
    return False


def handle(tg, db, update, username, aliases=None):
    if "callback_query" in update:
        try:
            social.profile_callback(tg, db, update["callback_query"])
        except TelegramError as e:
            logging.warning("profile callback: %s", e)
        return
    edited = "edited_message" in update
    msg = update.get("edited_message" if edited else "message")
    if not msg or "from" not in msg:
        return
    if msg["chat"]["type"] not in ("group", "supergroup"):
        if not edited and msg.get("text", "").startswith(("/start", "/help")):
            Ctx(tg, db, msg).say(HELP + "\n\nДобавь меня в группу и сделай администратором.")
        return
    ctx = Ctx(tg, db, msg)
    text = msg.get("text") or msg.get("caption") or ""
    if edited:  # правка не должна обходить фильтры
        ctx.ensure(ctx.user)
        guard(ctx, text, edited=True)
        return
    if msg.get("new_chat_members"):
        row = db.one("SELECT welcome FROM settings WHERE chat_id=?", (ctx.chat,))
        for user in msg["new_chat_members"]:
            if not user.get("is_bot"):
                ctx.ensure(user)
                template = html.escape(row[0] if row and row[0] else "Привет, {name}!")
                ctx.say(template.replace("{name}", link(user["id"], user.get("first_name"))))
        return
    if ctx.target and not ctx.target.get("is_bot"):
        ctx.ensure(ctx.target)  # запоминаем ник для команд через @
    ctx.ensure(ctx.user)
    ctx.add("msgs", 1)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    db.run("INSERT INTO activity_daily(chat_id,user_id,day,messages) VALUES(?,?,?,1) "
           "ON CONFLICT(chat_id,user_id,day) DO UPDATE SET messages=messages+1",
           (ctx.chat, ctx.uid, day))
    try:
        if guard(ctx, text):
            return
        func = find_command(ctx, username, aliases)
        if not func:
            return
        need = ctx.required(func)
        if need > 5:
            return ctx.say("Эта команда выключена в этом чате.")
        if need and ctx.rank() < need:
            return ctx.say(f"Нужен ранг {need} ({RANKS[need]}) или выше.")
        if func.target and not ctx.resolve():
            return
        func(ctx)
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
    aliases = register_slash_commands(tg)
    logging.info("Запущен @%s", username)
    offset = 0
    while True:
        try:
            updates = tg.call("getUpdates", offset=offset, timeout=50,
                               allowed_updates=["message", "edited_message", "callback_query"])
        except TelegramError as e:
            logging.warning("getUpdates: %s", e)
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                handle(tg, db, update, username, aliases)
            except Exception:
                logging.exception("Ошибка в обновлении %s", update["update_id"])


if __name__ == "__main__":
    main()
