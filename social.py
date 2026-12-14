import html
import time

from core import command, link

# слово: (эмодзи, что сделал)
RP = {"обнять": ("🤗", "обнимает"), "поцеловать": ("😘", "целует"), "погладить": ("🫳", "гладит"),
      "ударить": ("👊", "бьёт"), "укусить": ("😬", "кусает"), "пнуть": ("🦵", "пинает"),
      "покормить": ("🍕", "кормит"), "пожать": ("🤝", "жмёт руку"), "похвалить": ("👏", "хвалит"),
      "ткнуть": ("👉", "тыкает в"), "разбудить": ("⏰", "будит"), "пятюня": ("✋", "даёт пять")}


@command(*RP)
def roleplay(ctx):
    if ctx.target:
        emoji, verb = RP[ctx.cmd]
        who = link(ctx.target["id"], ctx.target.get("first_name"))
        tail = f" {html.escape(ctx.args[:100])}" if ctx.args else ""
        ctx.say(f"{emoji} {ctx.me} {verb} {who}{tail}")


@command("профиль", "кто я", "profile")
def profile(ctx):
    user = ctx.target or ctx.user
    ctx.ensure(user)
    uid = user["id"]
    msgs, rep, coins, warns = (ctx.get(f, uid) for f in ("msgs", "rep", "coins", "warns"))
    ctx.say(f"👤 {ctx.name_of(uid)}\nСообщений: {msgs}\nРепутация: {rep}\n"
            f"Монеты: {coins}\nПредупреждения: {warns}/3")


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


@command("+", "+реп", "спасибо", "-реп")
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


@command("брак")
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


@command("+заметка")
def add_note(ctx):
    if not ctx.can("can_change_info"):
        return ctx.say("Заметки добавляют админы.")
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
