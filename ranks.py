import html

from core import COMMANDS, RANKS, command, link


@command("ранг", "повысить", rank=4, target=True)
def set_rank(ctx):
    if not ctx.target or ctx.args not in ("0", "1", "2", "3", "4"):
        levels = "\n".join(f"{i} — {n}" for i, n in enumerate(RANKS[:5]))
        return ctx.say(f"Пиши: ранг @ник 2\n{levels}")
    uid, level, mine = ctx.target["id"], int(ctx.args), ctx.rank()
    if ctx.target.get("is_bot") or uid == ctx.uid or ctx.rank(uid) >= mine or level >= mine:
        return ctx.say("Можно менять ранг только тем, кто ниже тебя, и давать ранг ниже своего.")
    ctx.ensure(ctx.target)
    ctx.db.run("INSERT INTO ranks VALUES(?,?,?) ON CONFLICT(chat_id,user_id) DO UPDATE SET level=excluded.level",
               (ctx.chat, uid, level))
    ctx.say(f"🎖 {link(uid, ctx.target.get('first_name'))}: ранг «{RANKS[level]}».")


@command("ранги", "модеры", "ranks")
def list_ranks(ctx):
    rows = ctx.db.run("SELECT user_id,level FROM ranks WHERE chat_id=? AND level>0 ORDER BY level DESC", (ctx.chat,))
    lines = [f"{ctx.name_of(u)}: {RANKS[lv]}" for u, lv in rows]
    ctx.say("🎖 Ранги\n" + ("\n".join(lines) if lines else "Пока не назначены.") +
            "\nСоздатель чата и админы с правом блокировки имеют ранг автоматически.")


def label(level):
    return "выкл" if level > 5 else str(level)


@command("доступ", rank=5)
def access(ctx):
    parts = ctx.args.lower().replace("ё", "е").split()
    if len(parts) != 2:
        funcs = {f.key: f for f in COMMANDS.values()}
        lines = [f"{key}: {label(ctx.required(f))}" for key, f in funcs.items() if ctx.required(f)]
        return ctx.say("🔐 Минимальные ранги\n" + html.escape("\n".join(lines)) +
                       "\n\nИзменить: доступ мут 2 · доступ казино выкл")
    name, value = parts
    func = COMMANDS.get(name)
    if not func or func.key == "доступ" or value not in ("0", "1", "2", "3", "4", "5", "выкл"):
        return ctx.say("Пиши: доступ команда 0-5 или выкл")
    level = 6 if value == "выкл" else int(value)
    ctx.db.run("INSERT INTO access VALUES(?,?,?) ON CONFLICT(chat_id,cmd) DO UPDATE SET level=excluded.level",
               (ctx.chat, func.key, level))
    ctx.say(f"🔐 {html.escape(func.key)}: {label(level)}")
