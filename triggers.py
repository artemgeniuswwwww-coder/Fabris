import html
import re

import moderation
from core import COMMANDS, command

ACTIONS = ("удалить", "варн", "мут", "кик", "бан")
FORMAT = ("Пиши так:\n+триггер удалить слово\n+триггер варн фраза из слов\n"
          "+триггер мут 30м слово\n+триггер бан слово*\n* в конце ловит любые окончания.")


def norm(text):
    return text.lower().replace("ё", "е")


def matches(phrase, text):
    stem = phrase.endswith("*")
    pattern = r"(?<!\w)" + re.escape(phrase.rstrip("*")) + ("" if stem else r"(?!\w)")
    return re.search(pattern, text) is not None


def find(ctx, text):
    """Самое строгое из сработавших правил: (действие, секунды) или None."""
    rows = ctx.db.run("SELECT phrase,action,seconds FROM triggers WHERE chat_id=?", (ctx.chat,))
    text = norm(text)
    hits = [(a, s) for p, a, s in rows if matches(p, text)]
    return max(hits, key=lambda h: (ACTIONS.index(h[0]), h[1])) if hits else None


@command("+триггер", rank=4)
def add(ctx):
    action, _, rest = ctx.args.partition(" ")
    action, rest, seconds = action.lower(), rest.strip(), 0
    if action == "мут":
        term, _, tail = rest.partition(" ")
        seconds = moderation.duration(term)
        if seconds:
            rest = tail.strip()
        seconds = seconds or 3600
    phrase = norm(rest)
    if action not in ACTIONS or len(phrase.rstrip("*")) < 2 or len(phrase) > 100:
        return ctx.say(FORMAT)
    # нельзя настроить наказание, на которое нет своих прав
    needed = ctx.required(COMMANDS[action])
    if ctx.rank() < min(needed, 5):
        return ctx.say("Твоего ранга не хватает для такого наказания.")
    ctx.db.run("INSERT INTO triggers VALUES(?,?,?,?) ON CONFLICT(chat_id,phrase) "
               "DO UPDATE SET action=excluded.action, seconds=excluded.seconds",
               (ctx.chat, phrase, action, seconds))
    ctx.say(f"🚨 Триггер «{html.escape(phrase)}»: {action}"
            f"{' ' + moderation.human(seconds) if seconds else ''}. Действует на участников без ранга.")


@command("-триггер", rank=4)
def remove(ctx):
    ctx.db.run("DELETE FROM triggers WHERE chat_id=? AND phrase=?", (ctx.chat, norm(ctx.args)))
    ctx.say("Убрал.")


@command("триггеры", rank=1)
def show(ctx):
    rows = ctx.db.run("SELECT phrase,action,seconds FROM triggers WHERE chat_id=?", (ctx.chat,))
    lines = [f"{html.escape(p)}: {a}{' ' + moderation.human(s) if s else ''}" for p, a, s in rows]
    ctx.say("🚨 Триггеры\n" + "\n".join(lines) if lines else FORMAT)
