import html
import re
import time

from core import command, link

UNITS = {"с": 1, "м": 60, "ч": 3600, "д": 86400, "н": 604800}
WARN_LIMIT = 3
MUTED = {"can_send_messages": False, "can_send_audios": False, "can_send_documents": False,
         "can_send_photos": False, "can_send_videos": False, "can_send_video_notes": False,
         "can_send_voice_notes": False, "can_send_polls": False,
         "can_send_other_messages": False, "can_add_web_page_previews": False}


def duration(text):
    m = re.match(r"(\d+)\s*([смчдн])", text.strip().lower())
    return int(m[1]) * UNITS[m[2]] if m else 0


def restrict(ctx, user_id, seconds):
    params = {"chat_id": ctx.chat, "user_id": user_id, "permissions": MUTED,
              "use_independent_chat_permissions": True}
    if seconds:
        # меньше 30 секунд Telegram считает «навсегда»
        params["until_date"] = int(time.time()) + max(seconds, 35)
    ctx.tg.call("restrictChatMember", **params)


def punish(ctx, user, action, seconds=3600):
    """Наказывает и возвращает текст для чата. Права проверяет вызывающий."""
    uid = user["id"]
    ctx.ensure(user)
    who = link(uid, user.get("first_name"))
    if action == "мут":
        restrict(ctx, uid, seconds)
        return f"🔇 {who} в муте на {human(seconds)}."
    if action == "варн":
        count = ctx.get("warns", uid) + 1
        if count < WARN_LIMIT:
            ctx.put("warns", count, uid)
            return f"⚠️ {who}: предупреждение {count}/{WARN_LIMIT}."
        result = punish(ctx, user, "бан")
        ctx.put("warns", 0, uid)
        return f"{result} Набрано {WARN_LIMIT} предупреждения."
    ctx.tg.call("banChatMember", chat_id=ctx.chat, user_id=uid)
    ctx.db.run("DELETE FROM ranks WHERE chat_id=? AND user_id=?", (ctx.chat, uid))
    if action == "кик":
        ctx.tg.call("unbanChatMember", chat_id=ctx.chat, user_id=uid)
        return f"👢 {who} кикнут."
    return f"⛔ {who} забанен."


def human(seconds):
    if not seconds:
        return "навсегда"
    for size, unit in ((86400, "д"), (3600, "ч"), (60, "мин")):
        if seconds >= size and seconds % size == 0:
            return f"{seconds // size} {unit}"
    return f"{seconds} сек"


def victim(ctx, protect=True):
    if not ctx.target:
        ctx.say("Кого? Ответь на сообщение или добавь @ник: мут 10м @ник")
    elif protect and ctx.member(ctx.target["id"])["status"] in ("creator", "administrator"):
        ctx.say("Это админ Telegram, его я наказать не могу.")
    elif protect and (ctx.target["id"] == ctx.uid or ctx.rank(ctx.target["id"]) >= ctx.rank()):
        ctx.say("Наказывать можно только тех, чей ранг ниже твоего.")
    else:
        ctx.ensure(ctx.target)
        return ctx.target


@command("мут", "mute", rank=1, target=True)
def mute(ctx):
    user = victim(ctx)
    if user:
        seconds = duration(ctx.args)
        if not seconds and ctx.args[:1].isdigit():
            return ctx.say("Срок пиши так: мут 10м, мут 2ч, мут 1д.")
        ctx.say(punish(ctx, user, "мут", seconds or 3600))


@command("размут", "unmute", rank=1, target=True)
def unmute(ctx):
    user = victim(ctx, protect=False)
    if user:
        permissions = ctx.tg.call("getChat", chat_id=ctx.chat)["permissions"]
        ctx.tg.call("restrictChatMember", chat_id=ctx.chat, user_id=user["id"],
                    permissions=permissions, use_independent_chat_permissions=True)
        ctx.say(f"🔊 {link(user['id'], user.get('first_name'))} снова может писать.")


@command("бан", "ban", rank=3, target=True)
def ban(ctx):
    user = victim(ctx)
    if user:
        ctx.say(punish(ctx, user, "бан"))


@command("разбан", "unban", rank=3, target=True)
def unban(ctx):
    user = victim(ctx, protect=False)
    if user:
        ctx.tg.call("unbanChatMember", chat_id=ctx.chat, user_id=user["id"], only_if_banned=True)
        ctx.say(f"✅ {link(user['id'], user.get('first_name'))} разбанен.")


@command("кик", "kick", rank=2, target=True)
def kick(ctx):
    user = victim(ctx)
    if user:
        ctx.say(punish(ctx, user, "кик"))


@command("варн", "warn", rank=1, target=True)
def warn(ctx):
    user = victim(ctx)
    if user:
        ctx.say(punish(ctx, user, "варн"))


@command("снятьварн", "unwarn", rank=1, target=True)
def unwarn(ctx):
    user = victim(ctx, protect=False)
    if user:
        uid = user["id"]
        ctx.put("warns", max(ctx.get("warns", uid) - 1, 0), uid)
        ctx.say(f"Снял предупреждение с {link(uid, user.get('first_name'))}.")


@command("удалить", "del", rank=1)
def delete(ctx):
    if ctx.msg.get("reply_to_message"):
        for mid in (ctx.msg["reply_to_message"]["message_id"], ctx.msg["message_id"]):
            ctx.tg.call("deleteMessage", chat_id=ctx.chat, message_id=mid)


@command("закреп", "pin", rank=2)
def pin(ctx):
    if ctx.msg.get("reply_to_message"):
        ctx.tg.call("pinChatMessage", chat_id=ctx.chat,
                    message_id=ctx.msg["reply_to_message"]["message_id"])


def setting(ctx, column, value):
    ctx.db.run(f"INSERT INTO settings(chat_id,{column}) VALUES(?,?) "
               f"ON CONFLICT(chat_id) DO UPDATE SET {column}=excluded.{column}",
               (ctx.chat, value))
    ctx.say("Сохранил.")


@command("+приветствие", rank=4)
def set_welcome(ctx):
    setting(ctx, "welcome", ctx.args)


@command("+правила", rank=4)
def set_rules(ctx):
    setting(ctx, "rules", ctx.args)


@command("антиспам", rank=4)
def antispam(ctx):
    setting(ctx, "antispam", int(ctx.args.lower() != "выкл"))


@command("антиссылки", rank=4)
def antilink(ctx):
    setting(ctx, "antilink", int(ctx.args.lower() != "выкл"))


@command("правила", "rules")
def rules(ctx):
    row = ctx.db.one("SELECT rules FROM settings WHERE chat_id=?", (ctx.chat,))
    ctx.say(html.escape(row[0]) if row and row[0]
            else "Правила не заданы. Админ: +правила текст")
