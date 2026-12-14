import html
import random

from core import command

BALL = ["Да", "Нет", "Определённо", "Вряд ли", "Спроси позже", "Без сомнений", "Даже не думай", "Скорее да"]
JOKES = ["Программист ставит на тумбочку два стакана: с водой и пустой. Вдруг захочет пить, а вдруг нет.",
         "— Ты где был? — Деплоил. — А почему в слезах? — Задеплоил.",
         "Оптимист: стакан наполовину полон. Программист: стакан вдвое больше, чем нужно."]


def wait_text(seconds):
    return f"{seconds // 3600} ч {seconds % 3600 // 60} мин" if seconds >= 60 else f"{seconds} сек"


def bet_of(ctx, text):
    """Ставка из текста; None, если она не подходит."""
    if text.isascii() and text.isdigit() and 0 < int(text) <= ctx.get("coins"):
        return int(text)
    ctx.say(f"Укажи ставку от 1 до {ctx.get('coins')}.")


@command("бонус")
def bonus(ctx):
    left = ctx.cooldown("last_bonus", 86400)
    if left:
        return ctx.say(f"Следующий бонус через {wait_text(left)}.")
    ctx.add("coins", 100)
    ctx.say(f"🎁 +100 монет. Баланс: {ctx.get('coins')}")


@command("ферма")
def farm(ctx):
    left = ctx.cooldown("last_farm", 4 * 3600)
    if left:
        return ctx.say(f"Урожай созреет через {wait_text(left)}.")
    gain = random.randint(10, 60)
    ctx.add("coins", gain)
    ctx.say(f"🌾 Урожай: +{gain}. Баланс: {ctx.get('coins')}")


@command("баланс")
def balance(ctx):
    ctx.say(f"💰 {ctx.me}: {ctx.get('coins')}")


@command("передать")
def transfer(ctx):
    if not ctx.target or ctx.target["id"] == ctx.uid or ctx.target.get("is_bot"):
        return ctx.say("Ответь на сообщение получателя: передать 50")
    amount = bet_of(ctx, ctx.args)
    if amount:
        ctx.ensure(ctx.target)
        ctx.add("coins", -amount)
        ctx.add("coins", amount, ctx.target["id"])
        ctx.say(f"💸 {ctx.me} → {ctx.name_of(ctx.target['id'])}: {amount}")


@command("казино")
def casino(ctx):
    bet = bet_of(ctx, ctx.args)
    if bet:
        win = random.random() < 0.47
        ctx.add("coins", bet if win else -bet)
        ctx.say(f"🎰 {'Выигрыш' if win else 'Проигрыш'}: {bet}. Баланс: {ctx.get('coins')}")


duels = {}


@command("дуэль")
def duel(ctx):
    t = ctx.target
    if not t or t["id"] == ctx.uid or t.get("is_bot"):
        return ctx.say("Ответь на сообщение соперника: дуэль 20")
    bet = bet_of(ctx, ctx.args)
    if bet:
        ctx.ensure(t)
        duels[(ctx.chat, t["id"])] = (ctx.uid, bet)
        ctx.say(f"⚔️ {ctx.me} вызывает {ctx.name_of(t['id'])} на {bet}. Напиши «принять».")


@command("принять")
def accept(ctx):
    item = duels.pop((ctx.chat, ctx.uid), None)
    if not item:
        return
    rival, bet = item
    if min(ctx.get("coins"), ctx.get("coins", rival)) < bet:
        return ctx.say("У кого-то уже не хватает монет.")
    winner, loser = random.sample([ctx.uid, rival], 2)
    ctx.add("coins", bet, winner)
    ctx.add("coins", -bet, loser)
    ctx.say(f"🔫 Победил {ctx.name_of(winner)} и забрал {bet}.")


@command("кнб")
def rps(ctx):
    beats = {"камень": "ножницы", "ножницы": "бумага", "бумага": "камень"}
    mine, yours = random.choice(list(beats)), ctx.args.lower()
    if yours not in beats:
        return ctx.say("Пиши: кнб камень / ножницы / бумага")
    result = "Ничья" if mine == yours else "Ты победил" if beats[yours] == mine else "Я победил"
    ctx.say(f"У меня {mine}. {result}!")


secrets = {}


@command("угадайка")
def guess_start(ctx):
    secrets[ctx.chat] = random.randint(1, 100)
    ctx.say("Загадал число от 1 до 100. Пиши: число 50. Приз 30 монет.")


@command("число")
def guess(ctx):
    secret = secrets.get(ctx.chat)
    if secret is None or not (ctx.args.isascii() and ctx.args.isdigit()):
        return ctx.say("Начни игру словом «угадайка», потом пиши: число 50")
    if int(ctx.args) == secret:
        del secrets[ctx.chat]
        ctx.add("coins", 30)
        return ctx.say(f"🎯 {ctx.me} угадал! +30 монет.")
    ctx.say("Больше ⬆️" if int(ctx.args) < secret else "Меньше ⬇️")


@command("кубик", "дартс", "баскет", "футбол", "боулинг", "слоты")
def dice(ctx):
    emoji = {"кубик": "🎲", "дартс": "🎯", "баскет": "🏀", "футбол": "⚽", "боулинг": "🎳", "слоты": "🎰"}
    extra = {"message_thread_id": ctx.msg["message_thread_id"]} if ctx.msg.get("is_topic_message") else {}
    ctx.tg.call("sendDice", chat_id=ctx.chat, emoji=emoji[ctx.cmd], **extra)


@command("монетка")
def coin(ctx):
    ctx.say("🪙 " + random.choice(["Орёл", "Решка"]))


@command("шар")
def ball(ctx):
    ctx.say("🎱 " + random.choice(BALL))


@command("рандом")
def rand(ctx):
    parts = ctx.args.split()
    try:
        low, high = sorted(map(int, parts)) if len(parts) == 2 else (1, 100)
    except ValueError:
        low, high = 1, 100
    ctx.say(f"🔢 {random.randint(low, high)}")


@command("выбери")
def choose(ctx):
    options = [o.strip() for o in ctx.args.split(" или ") if o.strip()]
    if len(options) > 1:
        ctx.say(html.escape(random.choice(options)))
    else:
        ctx.say("Пиши: выбери чай или кофе")


@command("кто")
def who(ctx):
    rows = ctx.db.run("SELECT user_id FROM users WHERE chat_id=? AND msgs>0", (ctx.chat,))
    if rows and ctx.args:
        ctx.say(f"🔮 {html.escape(ctx.args[:100])}: {ctx.name_of(random.choice(rows)[0])}")


@command("шанс")
def chance(ctx):
    ctx.say(f"📊 Вероятность: {random.randint(0, 100)}%")


@command("анекдот")
def joke(ctx):
    ctx.say(random.choice(JOKES))
