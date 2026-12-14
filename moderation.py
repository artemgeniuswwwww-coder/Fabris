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


def check(ctx, right="can_restrict_members", protect=True):
    if not ctx.can(right):
        ctx.say("Нужны права администратора.")
    elif not ctx.target:
        ctx.say("Ответь этой командой на сообщение нужного человека.")
    elif protect and ctx.is_admin(ctx.target["id"]):
        ctx.say("Администраторов не трогаю.")
    else:
        ctx.ensure(ctx.target)
        return link(ctx.target["id"], ctx.target.get("first_name"))


def restrict(ctx, user_id, seconds):
    params = {"chat_id": ctx.chat, "user_id": user_id, "permissions": MUTED,
              "use_independent_chat_permissions": True}
    if seconds:
        # меньше 30 секунд Telegram считает «навсегда»
        params["until_date"] = int(time.time()) + max(seconds, 35)
    ctx.tg.call("restrictChatMember", **params)


@command("мут", "mute")
def mute(ctx):
    who = check(ctx)
    if who:
        seconds = duration(ctx.args) if ctx.args else 3600
        if not seconds:
            return ctx.say("Срок пиши так: мут 10м, мут 2ч, мут 1д.")
        restrict(ctx, ctx.target["id"], seconds)
        ctx.say(f"🔇 {who} в муте ({ctx.args or '1ч'}).")


@command("размут", "unmute")
def unmute(ctx):
    who = check(ctx, protect=False)
    if who:
        permissions = ctx.tg.call("getChat", chat_id=ctx.chat)["permissions"]
        ctx.tg.call("restrictChatMember", chat_id=ctx.chat, user_id=ctx.target["id"],
                    permissions=permissions, use_independent_chat_permissions=True)
        ctx.say(f"🔊 {who} снова может писать.")


@command("бан", "ban")
def ban(ctx):
    who = check(ctx)
    if who:
        ctx.tg.call("banChatMember", chat_id=ctx.chat, user_id=ctx.target["id"])
        ctx.say(f"⛔ {who} забанен.")


@command("разбан", "unban")
def unban(ctx):
    who = check(ctx, protect=False)
    if who:
        ctx.tg.call("unbanChatMember", chat_id=ctx.chat, user_id=ctx.target["id"],
                    only_if_banned=True)
        ctx.say(f"✅ {who} разбанен.")


@command("кик", "kick")
def kick(ctx):
    who = check(ctx)
    if who:
        ctx.tg.call("banChatMember", chat_id=ctx.chat, user_id=ctx.target["id"])
        ctx.tg.call("unbanChatMember", chat_id=ctx.chat, user_id=ctx.target["id"])
        ctx.say(f"👢 {who} кикнут.")


@command("варн", "warn")
def warn(ctx):
    who = check(ctx)
    if who:
        uid = ctx.target["id"]
        count = ctx.get("warns", uid) + 1
        if count >= WARN_LIMIT:
            ctx.tg.call("banChatMember", chat_id=ctx.chat, user_id=uid)
            ctx.put("warns", 0, uid)
            ctx.say(f"⛔ {who}: {WARN_LIMIT} предупреждения, бан.")
        else:
            ctx.put("warns", count, uid)
            ctx.say(f"⚠️ {who}: предупреждение {count}/{WARN_LIMIT}.")


@command("снятьварн", "unwarn")
def unwarn(ctx):
    who = check(ctx, protect=False)
    if who:
        ctx.put("warns", max(ctx.get("warns", ctx.target["id"]) - 1, 0), ctx.target["id"])
        ctx.say(f"Снял предупреждение с {who}.")


@command("удалить", "del")
def delete(ctx):
    if ctx.can("can_delete_messages") and ctx.msg.get("reply_to_message"):
        for mid in (ctx.msg["reply_to_message"]["message_id"], ctx.msg["message_id"]):
            ctx.tg.call("deleteMessage", chat_id=ctx.chat, message_id=mid)


@command("закреп", "pin")
def pin(ctx):
    if ctx.can("can_pin_messages") and ctx.msg.get("reply_to_message"):
        ctx.tg.call("pinChatMessage", chat_id=ctx.chat,
                    message_id=ctx.msg["reply_to_message"]["message_id"])


def setting(ctx, column, value):
    if not ctx.can("can_change_info"):
        return ctx.say("Нужны права на изменение настроек чата.")
    ctx.db.run(f"INSERT INTO settings(chat_id,{column}) VALUES(?,?) "
               f"ON CONFLICT(chat_id) DO UPDATE SET {column}=excluded.{column}",
               (ctx.chat, value))
    ctx.say("Сохранил.")


@command("+приветствие")
def set_welcome(ctx):
    setting(ctx, "welcome", ctx.args)


@command("+правила")
def set_rules(ctx):
    setting(ctx, "rules", ctx.args)


@command("антиспам")
def antispam(ctx):
    setting(ctx, "antispam", int(ctx.args.lower() != "выкл"))


@command("антиссылки")
def antilink(ctx):
    setting(ctx, "antilink", int(ctx.args.lower() != "выкл"))


@command("правила", "rules")
def rules(ctx):
    row = ctx.db.one("SELECT rules FROM settings WHERE chat_id=?", (ctx.chat,))
    ctx.say(html.escape(row[0]) if row and row[0]
            else "Правила не заданы. Админ: +правила текст")
