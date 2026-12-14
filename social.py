import html
import time
from datetime import datetime, timezone

from core import COMMANDS, RANKS, command, link

# слово: (эмодзи, что сделал)
RP = {"обнять": ("🤗", "обнимает"), "поцеловать": ("😘", "целует"), "погладить": ("🫳", "гладит"),
      "ударить": ("👊", "бьёт"), "укусить": ("😬", "кусает"), "пнуть": ("🦵", "пинает"),
      "покормить": ("🍕", "кормит"), "пожать": ("🤝", "жмёт руку"), "похвалить": ("👏", "хвалит"),
      "ткнуть": ("👉", "тыкает в"), "разбудить": ("⏰", "будит"), "пятюня": ("✋", "даёт пять"),
      "чмокнуть": ("💋", "чмокает"), "пощекотать": ("🪶", "щекочет"), "потискать": ("🧸", "тискает"),
      "успокоить": ("🫂", "успокаивает"), "поздравить": ("🎉", "поздравляет"),
      "поблагодарить": ("🙏", "благодарит"), "угостить": ("🍫", "угощает шоколадкой"),
      "напоить": ("🍵", "поит чаем"), "укрыть": ("🛌", "укрывает пледом"),
      "приласкать": ("🥰", "ласково треплет"), "щелкнуть": ("🫰", "щёлкает по носу"),
      "толкнуть": ("🫷", "толкает"), "напугать": ("👻", "пугает"), "защитить": ("🛡", "защищает"),
      "поддержать": ("💪", "поддерживает"), "рассмешить": ("😂", "смешит"),
      "пригласить": ("💃", "зовёт танцевать"), "удивить": ("😲", "удивляет"),
      "заколдовать": ("🪄", "заколдовывает"), "облить": ("💦", "обливает водой"),
      "закидать": ("❄️", "закидывает снежками"), "арестовать": ("🚓", "арестовывает понарошку"),
      "вылечить": ("💊", "лечит"), "наградить": ("🏅", "награждает"), "догнать": ("🏃", "догоняет")}


def custom_rp(ctx, name):
    return ctx.db.one("SELECT emoji,verb FROM custom_rp WHERE chat_id=? AND name=?", (ctx.chat, name))


@command("рп", *RP, target=True)
def roleplay(ctx):
    if ctx.cmd == "рп":
        own = [r[0] for r in ctx.db.run("SELECT name FROM custom_rp WHERE chat_id=?", (ctx.chat,))]
        return ctx.say("🎭 РП: " + html.escape(", ".join([*RP, *own])) +
                       "\nСвоё: +рп лизнуть 👅 облизывает")
    if ctx.target:
        emoji, verb = RP.get(ctx.cmd) or custom_rp(ctx, ctx.cmd)
        who = link(ctx.target["id"], ctx.target.get("first_name"))
        tail = f" {html.escape(ctx.args[:100])}" if ctx.args else ""
        ctx.say(f"{emoji} {ctx.me} {html.escape(verb)} {who}{tail}")


@command("+рп", rank=1)
def add_rp(ctx):
    parts = ctx.args.split(maxsplit=2)
    if len(parts) < 3 or len(parts[0]) > 30 or len(parts[1]) > 8 or len(parts[2]) > 100:
        return ctx.say("Формат: +рп слово эмодзи что делает\nПример: +рп лизнуть 👅 облизывает")
    name = parts[0].lower().replace("ё", "е")
    if name in COMMANDS:
        return ctx.say("Такая команда уже есть.")
    ctx.db.run("INSERT INTO custom_rp VALUES(?,?,?,?) ON CONFLICT(chat_id,name) "
               "DO UPDATE SET emoji=excluded.emoji, verb=excluded.verb", (ctx.chat, name, parts[1], parts[2]))
    ctx.say("Добавил. Ответь этим словом на сообщение или добавь @ник.")


@command("-рп", rank=1)
def del_rp(ctx):
    ctx.db.run("DELETE FROM custom_rp WHERE chat_id=? AND name=?",
               (ctx.chat, ctx.args.lower().replace("ё", "е")))
    ctx.say("Удалил.")


def profile_keyboard(uid):
    return {"inline_keyboard": [
        [{"text": "🗓 Описание", "callback_data": f"profile:desc:{uid}"},
         {"text": "🏆 Награды", "callback_data": f"profile:awards:{uid}"}],
        [{"text": "👥 Кружки", "callback_data": f"profile:circles:{uid}"},
         {"text": "🗂 Закладки", "callback_data": f"profile:bookmarks:{uid}"}],
        [{"text": "⬅️ Профиль", "callback_data": f"profile:main:{uid}"}],
    ]}


def profile_view(ctx, uid, tab="main"):
    row = ctx.db.one("SELECT name,msgs,rep,coins,warns,first_seen,last_active,description FROM users "
                     "WHERE chat_id=? AND user_id=?", (ctx.chat, uid))
    if not row:
        return "Профиль пока пуст. Пользователь должен написать в чат."
    name, msgs, rep, coins, warns, first_seen, last_active, description = row
    rank = RANKS[ctx.rank(uid)]
    now = int(time.time())
    first = datetime.fromtimestamp(first_seen or now, timezone.utc).strftime("%d.%m.%Y")
    ago = max(0, now - (last_active or now))
    last = f"{ago // 86400} дн." if ago >= 86400 else f"{ago // 3600} ч" if ago >= 3600 else f"{ago // 60} мин." if ago >= 60 else "только что"
    if tab == "desc":
        return f"👤 {link(uid, name)}\n📝 Описание\n{html.escape(description or 'Описание пока не добавлено.')}\n\nПервое появление: {first}\nПоследний актив: {last}"
    if tab == "awards":
        rows = ctx.db.run("SELECT title FROM profile_awards WHERE chat_id=? AND user_id=? ORDER BY created_at", (ctx.chat, uid))
        return "🏆 Награды\n" + ("\n".join("• " + html.escape(r[0]) for r in rows) if rows else "Наград пока нет.")
    if tab == "circles":
        rows = ctx.db.run("SELECT title FROM profile_circles WHERE chat_id=? AND user_id=? ORDER BY title", (ctx.chat, uid))
        return "👥 Кружки\n" + ("\n".join("• " + html.escape(r[0]) for r in rows) if rows else "Пользователь пока не состоит в кружках.")
    if tab == "bookmarks":
        rows = ctx.db.run("SELECT title,url FROM profile_bookmarks WHERE chat_id=? AND user_id=? ORDER BY title", (ctx.chat, uid))
        return "🗂 Закладки\n" + ("\n".join(f"• <a href=\"{html.escape(url, quote=True)}\">{html.escape(title)}</a>" for title, url in rows) if rows else "Закладок пока нет.")
    activity = ctx.db.run("SELECT day,messages FROM activity_daily WHERE chat_id=? AND user_id=? "
                          "ORDER BY day DESC LIMIT 7", (ctx.chat, uid))
    activity_text = " | ".join(str(r[1]) for r in reversed(activity)) or "0"
    return (f"👤 {link(uid, name)}\n💚 Состоит в чате\n\n⭐ Ранг: {html.escape(rank.title())}\n"
            f"Сообщений: {msgs}\nРепутация: ✨ {rep}\nМонеты: {coins}\nПредупреждения: {warns}/3\n"
            f"Первое появление: {first}\nПоследний актив: {last}\nАктив (последние дни): {activity_text}")


@command("профиль", "кто я", "profile", target=True)
def profile(ctx):
    user = ctx.target or ctx.user
    ctx.ensure(user)
    uid = user["id"]
    ctx.say(profile_view(ctx, uid), reply_markup=profile_keyboard(uid))


def profile_callback(tg, db, callback):
    data = callback.get("data", "").split(":")
    if len(data) != 3 or data[0] != "profile" or data[1] not in {"main", "desc", "awards", "circles", "bookmarks"}:
        return False
    try:
        uid = int(data[2])
    except ValueError:
        return False
    msg = callback.get("message") or {}
    if msg.get("chat", {}).get("type") not in ("group", "supergroup"):
        return False
    ctx = Ctx(tg, db, {"chat": msg["chat"], "from": callback.get("from", {}), "message_id": msg.get("message_id")})
    ctx.chat = msg["chat"]["id"]
    tg.call("answerCallbackQuery", callback_query_id=callback["id"])
    tg.call("editMessageText", chat_id=ctx.chat, message_id=msg["message_id"],
            text=profile_view(ctx, uid, data[1]), parse_mode="HTML",
            reply_markup=profile_keyboard(uid), link_preview_options={"is_disabled": True})
    return True


@command("+описание")
def set_profile_description(ctx):
    description = ctx.args.strip()[:500]
    if not description:
        return ctx.say("Формат: +описание текст. Чтобы очистить, напиши +описание -")
    if description == "-":
        description = ""
    ctx.db.run("UPDATE users SET description=? WHERE chat_id=? AND user_id=?", (description, ctx.chat, ctx.uid))
    ctx.say("Описание профиля обновлено.")


def top(ctx, field, title):
    rows = ctx.db.run(f"SELECT user_id,name,{field} FROM users WHERE chat_id=? "
                      f"ORDER BY {field} DESC LIMIT 10", (ctx.chat,))
    # без ссылок, чтобы топ не пинговал людей
    lines = [f"{i}. {html.escape(name or '?')}: {value}" for i, (_, name, value) in enumerate(rows, 1)]
    ctx.say(f"🏆 {title}\n" + "\n".join(lines))


@command("топ", "стата", "top")
def top_msgs(ctx):
    top(ctx, "msgs", "Самые активные")


@command("топреп")
def top_rep(ctx):
    top(ctx, "rep", "Репутация")


@command("топмонет")
def top_coins(ctx):
    top(ctx, "coins", "Богачи")


@command("+", "+реп", "спасибо", "-реп", target=True)
def reputation(ctx):
    if not ctx.target or ctx.target["id"] == ctx.uid or ctx.target.get("is_bot"):
        return
    ctx.ensure(ctx.target)
    if ctx.cooldown("last_rep", 60):
        return ctx.say("Репутацию можно менять раз в минуту.")
    delta = -1 if ctx.cmd == "-реп" else 1
    ctx.add("rep", delta, ctx.target["id"])
    ctx.say(f"{'👍' if delta > 0 else '👎'} Репутация {ctx.name_of(ctx.target['id'])}: "
            f"{ctx.get('rep', ctx.target['id'])}")


def spouse(ctx, uid):
    row = ctx.db.one("SELECT a,b,since FROM marriages WHERE chat_id=? AND (a=? OR b=?)",
                     (ctx.chat, uid, uid))
    return (row[1] if row[0] == uid else row[0], row[2]) if row else None


# предложения живут в памяти и сбрасываются при перезапуске
proposals = {}


@command("брак", target=True)
def propose(ctx):
    t = ctx.target
    if not t or t["id"] == ctx.uid or t.get("is_bot"):
        return ctx.say("Ответь словом «брак» на сообщение того, кому делаешь предложение.")
    ctx.ensure(t)
    if spouse(ctx, ctx.uid) or spouse(ctx, t["id"]):
        return ctx.say("Кто-то из вас уже в браке.")
    proposals[(ctx.chat, t["id"])] = ctx.uid
    ctx.say(f"💍 {ctx.me} делает предложение {ctx.name_of(t['id'])}.\nОтвет: «да» или «нет».")


@command("да", "нет")
def answer(ctx):
    who = proposals.pop((ctx.chat, ctx.uid), None)
    if who is None:
        return
    if ctx.cmd == "нет":
        return ctx.say(f"💔 {ctx.me} отказывает.")
    if spouse(ctx, who) or spouse(ctx, ctx.uid):
        return ctx.say("Поздно: кто-то уже в браке.")
    ctx.db.run("INSERT INTO marriages VALUES(?,?,?,?)", (ctx.chat, who, ctx.uid, int(time.time())))
    ctx.say(f"💞 {ctx.name_of(who)} и {ctx.me} теперь в браке!")


@command("развод")
def divorce(ctx):
    if not spouse(ctx, ctx.uid):
        return ctx.say("Ты не в браке.")
    ctx.db.run("DELETE FROM marriages WHERE chat_id=? AND (a=? OR b=?)", (ctx.chat, ctx.uid, ctx.uid))
    ctx.say(f"📄 {ctx.me} теперь свободен(а).")


@command("браки")
def marriages(ctx):
    rows = ctx.db.run("SELECT a,b,since FROM marriages WHERE chat_id=? ORDER BY since LIMIT 20", (ctx.chat,))
    lines = [f"{ctx.name_of(a)} + {ctx.name_of(b)}: {int((time.time() - s) // 86400)} дн."
             for a, b, s in rows]
    ctx.say("💞 Браки\n" + "\n".join(lines) if lines else "Браков пока нет.")


@command("+заметка", rank=4)
def add_note(ctx):
    name, _, body = ctx.args.partition(" ")
    if not body:
        return ctx.say("Формат: +заметка название текст")
    ctx.db.run("INSERT INTO notes VALUES(?,?,?) ON CONFLICT(chat_id,name) DO UPDATE SET body=excluded.body",
               (ctx.chat, name.lower(), body))
    ctx.say("Сохранил.")


@command("заметка")
def note(ctx):
    row = ctx.db.one("SELECT body FROM notes WHERE chat_id=? AND name=?", (ctx.chat, ctx.args.lower()))
    if row:
        return ctx.say(html.escape(row[0]))
    names = [r[0] for r in ctx.db.run("SELECT name FROM notes WHERE chat_id=?", (ctx.chat,))]
    ctx.say("Заметки: " + html.escape(", ".join(names)) if names else "Заметок нет.")
