"""Профиль «кто я»: график активности, сведения и кнопки."""
import html
import io
import os
import time
from datetime import datetime, timedelta, timezone

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from core import RANKS, command, link

TZ = timezone(timedelta(hours=float(os.getenv("TZ_OFFSET", "3"))))  # Минск
BUTTONS = [[("🗒 Описание", "about"), ("🏆 Награды", "awards")],
           [("👥 Кружки", "clubs"), ("🔖 Закладки", "marks")]]


def day_number(ts):
    return datetime.fromtimestamp(ts, TZ).date().toordinal()


def track(ctx):
    """Вызывается на каждое сообщение."""
    now = int(time.time())
    ctx.db.run("INSERT INTO info(chat_id,user_id,first_seen,last_seen) VALUES(?,?,?,?) "
               "ON CONFLICT(chat_id,user_id) DO UPDATE SET last_seen=excluded.last_seen, "
               "first_seen=COALESCE(info.first_seen, excluded.first_seen)", (ctx.chat, ctx.uid, now, now))
    ctx.db.run("INSERT INTO activity VALUES(?,?,?,1) ON CONFLICT(chat_id,user_id,day) "
               "DO UPDATE SET total=activity.total+1", (ctx.chat, ctx.uid, day_number(now)))


def plus(ctx, user_id):
    ctx.db.run("INSERT INTO info(chat_id,user_id,plus) VALUES(?,?,1) "
               "ON CONFLICT(chat_id,user_id) DO UPDATE SET plus=info.plus+1", (ctx.chat, user_id))


def chart(days, today):
    numbers = range(today - 13, today + 1)
    figure = Figure(figsize=(8, 4.2), dpi=110)
    axes = figure.subplots()
    axes.bar([datetime.fromordinal(n).strftime("%d.%m") for n in numbers],
             [days.get(n, 0) for n in numbers], color="#8aa64f")
    axes.set_title("Активность за 14 дней")
    axes.set_ylabel("Сообщений")
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.set_ylim(0, max([1, *days.values()]) * 1.15)
    axes.tick_params(axis="x", labelsize=8, rotation=45)
    axes.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    return buffer.getvalue()


def ago(seconds):
    if seconds < 60:
        return "только что"
    days, rest = divmod(int(seconds), 86400)
    parts = [(days, "дн."), (rest // 3600, "ч"), (rest % 3600 // 60, "мин")]
    return " ".join(f"{v} {u}" for v, u in parts if v)


@command("профиль", "кто я", "кто ты", "profile", target=True)
def profile(ctx):
    user = ctx.target or ctx.user
    ctx.ensure(user)
    uid, now = user["id"], time.time()
    first, last, pluses = ctx.db.one("SELECT first_seen,last_seen,plus FROM info WHERE chat_id=? AND user_id=?",
                                     (ctx.chat, uid)) or (None, None, 0)
    today = day_number(now)
    days = dict(ctx.db.run("SELECT day,total FROM activity WHERE chat_id=? AND user_id=? AND day>?",
                           (ctx.chat, uid, today - 30)))
    day, week, month = (sum(v for d, v in days.items() if d > today - n) for n in (1, 7, 30))
    status = ctx.member(uid)["status"]
    level = ctx.rank(uid)
    seen = f"{datetime.fromtimestamp(first, TZ):%d.%m.%Y} ({ago(now - first)})" if first else "Нет данных"
    text = (f"👤 Это пользователь {link(uid, user.get('first_name'))}\n"
            f"{'💔 Не состоит в чате' if status in ('left', 'kicked') else '💚 Состоит в чате'}\n\n"
            f"⭐ [{level}] Ранг: {RANKS[level]}\n"
            f"Репутация: ✨ {ctx.get('rep', uid)} | ➕ {pluses or 0}\n"
            f"Первое появление: {seen}\n"
            f"Последний актив: {ago(now - last) if last else 'Нет данных'}\n"
            f"Актив (д|н|м|весь): {day} | {week} | {month} | {ctx.get('msgs', uid)}\n"
            f"Монеты: {ctx.get('coins', uid)} · Предупреждения: {ctx.get('warns', uid)}/3")
    keyboard = {"inline_keyboard": [[{"text": t, "callback_data": f"{k}:{uid}"} for t, k in row]
                                    for row in BUTTONS]}
    extra = {"message_thread_id": ctx.msg["message_thread_id"]} if ctx.msg.get("is_topic_message") else {}
    try:
        ctx.tg.photo(ctx.chat, chart(days, today), text, keyboard, **extra)
    except Exception:  # нет права на фото — отвечаем текстом
        ctx.say(text, reply_markup=keyboard)


# ----- разделы под кнопками -----

def section(ctx, kind, uid):
    args = (ctx.chat, uid)
    who = ctx.name_of(uid)
    if kind == "about":
        row = ctx.db.one("SELECT about FROM info WHERE chat_id=? AND user_id=?", args)
        return f"🗒 Описание {who}\n" + (html.escape(row[0]) if row and row[0]
                                          else "Пусто. Добавить своё: +описание текст")
    if kind == "awards":
        rows = ctx.db.run("SELECT title FROM awards WHERE chat_id=? AND user_id=?", args)
        return f"🏆 Награды {who}\n" + ("\n".join("• " + html.escape(r[0]) for r in rows)
                                         or "Пока нет. Выдать: +награда @ник текст")
    if kind == "clubs":
        rows = ctx.db.run("SELECT name FROM clubs WHERE chat_id=? AND user_id=?", args)
        return f"👥 Кружки {who}\n" + ("\n".join("• " + html.escape(r[0]) for r in rows)
                                        or "Пока нет. Вступить: +кружок название")
    rows = ctx.db.run("SELECT name,url FROM bookmarks WHERE chat_id=? AND user_id=?", args)
    return f"🔖 Закладки {who}\n" + ("\n".join(f'• <a href="{u}">{html.escape(n)}</a>' for n, u in rows)
                                      or "Пока нет. Ответь на сообщение: +закладка название")


@command("описание", target=True)
def about(ctx):
    ctx.say(section(ctx, "about", (ctx.target or ctx.user)["id"]))


@command("+описание")
def set_about(ctx):
    ctx.db.run("INSERT INTO info(chat_id,user_id,about) VALUES(?,?,?) "
               "ON CONFLICT(chat_id,user_id) DO UPDATE SET about=excluded.about",
               (ctx.chat, ctx.uid, ctx.args[:300]))
    ctx.say("Описание сохранено.")


@command("награды", target=True)
def awards(ctx):
    ctx.say(section(ctx, "awards", (ctx.target or ctx.user)["id"]))


@command("+награда", rank=4, target=True)
def give_award(ctx):
    if not ctx.target or not ctx.args:
        return ctx.say("Пиши: +награда @ник за что")
    ctx.ensure(ctx.target)
    ctx.db.run("INSERT INTO awards VALUES(?,?,?) ON CONFLICT DO NOTHING",
               (ctx.chat, ctx.target["id"], ctx.args[:100]))
    ctx.say(f"🏆 {ctx.name_of(ctx.target['id'])} получает награду: {html.escape(ctx.args[:100])}")


@command("-награды", rank=4, target=True)
def clear_awards(ctx):
    if ctx.target:
        ctx.db.run("DELETE FROM awards WHERE chat_id=? AND user_id=?", (ctx.chat, ctx.target["id"]))
        ctx.say("Награды сняты.")


@command("кружки")
def clubs(ctx):
    rows = ctx.db.run("SELECT name,COUNT(*) FROM clubs WHERE chat_id=? GROUP BY name", (ctx.chat,))
    ctx.say("👥 Кружки\n" + ("\n".join(f"• {html.escape(n)}: {c}" for n, c in rows)
                              or "Пока нет. Создать: +кружок название"))


@command("+кружок")
def join(ctx):
    name = ctx.args.lower()[:40]
    if not name:
        return ctx.say("Пиши: +кружок название")
    ctx.db.run("INSERT INTO clubs VALUES(?,?,?) ON CONFLICT DO NOTHING", (ctx.chat, name, ctx.uid))
    ctx.say(f"Ты в кружке «{html.escape(name)}».")


@command("-кружок")
def leave(ctx):
    ctx.db.run("DELETE FROM clubs WHERE chat_id=? AND name=? AND user_id=?",
               (ctx.chat, ctx.args.lower()[:40], ctx.uid))
    ctx.say("Готово.")


@command("закладки")
def bookmarks(ctx):
    ctx.say(section(ctx, "marks", ctx.uid))


@command("+закладка")
def add_bookmark(ctx):
    reply = ctx.msg.get("reply_to_message")
    chat = str(ctx.chat)
    if not reply or not ctx.args or not chat.startswith("-100"):
        return ctx.say("Ответь на сообщение: +закладка название. Нужна супергруппа.")
    url = f"https://t.me/c/{chat[4:]}/{reply['message_id']}"
    ctx.db.run("INSERT INTO bookmarks VALUES(?,?,?,?) ON CONFLICT(chat_id,user_id,name) "
               "DO UPDATE SET url=excluded.url", (ctx.chat, ctx.uid, ctx.args[:40], url))
    ctx.say("Закладка сохранена.")


@command("-закладка")
def del_bookmark(ctx):
    ctx.db.run("DELETE FROM bookmarks WHERE chat_id=? AND user_id=? AND name=?",
               (ctx.chat, ctx.uid, ctx.args[:40]))
    ctx.say("Удалил.")
