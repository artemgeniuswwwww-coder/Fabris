import html
import random

import moderation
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


@command("передать", target=True)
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


@command("дуэль", target=True)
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


@command("рулетка", "русская рулетка")
def roulette(ctx):
    row = ctx.db.one("SELECT shots FROM roulette_state WHERE chat_id=? AND user_id=?", (ctx.chat, ctx.uid))
    shots = row[0] if row else 0
    # Первый выстрел всегда холостой; далее шанс выстрела 1 к 6.
    fired = shots > 0 and random.randrange(6) == 0
    ctx.db.run("INSERT INTO roulette_state(chat_id,user_id,shots) VALUES(?,?,1) "
               "ON CONFLICT(chat_id,user_id) DO UPDATE SET shots=shots+1", (ctx.chat, ctx.uid))
    if not fired:
        return ctx.say(f"🔫 {ctx.me}: Щёлк… повезло!")
    if ctx.member(ctx.uid)["status"] in ("creator", "administrator"):
        return ctx.say(f"💥 {ctx.me}: Выстрел! Но админа мут не берёт.")
    moderation.restrict(ctx, ctx.uid, 60)
    ctx.say(f"💥 {ctx.me}: Выстрел! Мут на минуту.")


@command("ставка")
def color_bet(ctx):
    parts = ctx.args.lower().replace("ё", "е").split()
    if len(parts) != 2 or parts[1] not in ("красное", "черное", "зеро"):
        return ctx.say("Пиши: ставка 20 красное / черное / зеро")
    bet = bet_of(ctx, parts[0])
    if bet:
        number = random.randrange(37)
        color = "зеро" if not number else "красное" if number % 2 else "черное"
        gain = bet * (35 if color == "зеро" else 1) if color == parts[1] else -bet
        ctx.add("coins", gain)
        ctx.say(f"🎡 {number}, {color}. {'+' if gain > 0 else ''}{gain}. Баланс: {ctx.get('coins')}")


@command("кости")
def bones(ctx):
    bet = bet_of(ctx, ctx.args)
    if bet:
        mine, yours = (random.randint(1, 6) + random.randint(1, 6) for _ in range(2))
        gain = bet if yours > mine else -bet if yours < mine else 0
        ctx.add("coins", gain)
        ctx.say(f"🎲 Ты: {yours}, я: {mine}. Итог: {gain}. Баланс: {ctx.get('coins')}")


hands = {}


def score(cards):
    total = sum(cards)
    aces = cards.count(11)
    while total > 21 and aces:
        total, aces = total - 10, aces - 1
    return total


def card():
    return random.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 10, 10, 10, 11])


@command("блэкджек", "21")
def blackjack(ctx):
    key = (ctx.chat, ctx.uid)
    if key in hands:
        return ctx.say("Игра уже идёт: «еще» или «хватит».")
    bet = bet_of(ctx, ctx.args)
    if bet:
        ctx.add("coins", -bet)
        hands[key] = (bet, [card(), card()])
        ctx.say(f"🃏 {ctx.me}: {score(hands[key][1])}. «еще» или «хватит»?")


@command("еще")
def hit(ctx):
    key = (ctx.chat, ctx.uid)
    if key not in hands:
        return
    cards = hands[key][1]
    cards.append(card())
    if score(cards) > 21:
        del hands[key]
        return ctx.say(f"🃏 {score(cards)}, перебор. Ставка проиграна.")
    ctx.say(f"🃏 {score(cards)}. «еще» или «хватит»?")


@command("хватит")
def stand(ctx):
    item = hands.pop((ctx.chat, ctx.uid), None)
    if not item:
        return
    bet, cards = item
    dealer = [card(), card()]
    while score(dealer) < 17:
        dealer.append(card())
    you, me = score(cards), score(dealer)
    back = bet * 2 if me > 21 or you > me else bet if you == me else 0
    ctx.add("coins", back)
    result = "Победа" if back > bet else "Ничья" if back else "Проигрыш"
    ctx.say(f"🃏 Ты: {you}, дилер: {me}. {result}. Баланс: {ctx.get('coins')}")


@command("рыбалка")
def fishing(ctx):
    left = ctx.cooldown("last_farm", 3600)
    if left:
        return ctx.say(f"Рыба вернётся через {wait_text(left)} (кулдаун общий с фермой).")
    fish, price = random.choice([("старый ботинок", 0), ("карась", 8), ("окунь", 12),
                                 ("щука", 25), ("сом", 40), ("золотая рыбка", 100)])
    ctx.add("coins", price)
    ctx.say(f"🎣 Улов: {fish}, +{price}. Баланс: {ctx.get('coins')}")


WORDS = ["телефон", "котенок", "ракета", "библиотека", "апельсин", "компьютер", "велосипед",
         "шоколад", "радуга", "пингвин", "чемодан", "маяк", "кактус", "самовар"]
QUIZ = [("Сколько планет в Солнечной системе?", "8"), ("Столица Японии?", "токио"),
        ("Самый большой океан?", "тихий"), ("Сколько ног у паука?", "8"),
        ("Химический символ золота?", "au"), ("Столица Австралии?", "канберра"),
        ("Сколько секунд в часе?", "3600"), ("Какой газ растения поглощают при фотосинтезе?", "углекислый")]
tasks, hangman, codes = {}, {}, {}


def ask(ctx, question, answer):
    tasks[ctx.chat] = answer
    ctx.say(f"{question}\nОтвечай: ответ …  (приз 20 монет)")


@command("викторина")
def quiz(ctx):
    ask(ctx, "❓ " + (item := random.choice(QUIZ))[0], item[1])


@command("анаграмма")
def anagram(ctx):
    word = random.choice(WORDS)
    ask(ctx, "🔤 Собери слово: " + "".join(random.sample(word, len(word))).upper(), word)


@command("пример")
def math_task(ctx):
    a, b, c = random.randint(2, 12), random.randint(2, 12), random.randint(1, 50)
    ask(ctx, f"🧮 {a} × {b} + {c} = ?", str(a * b + c))


@command("ответ")
def reply_task(ctx):
    if ctx.args.lower().replace("ё", "е") == tasks.get(ctx.chat):
        del tasks[ctx.chat]
        ctx.add("coins", 20)
        ctx.say(f"✅ {ctx.me}, верно! +20 монет.")


@command("виселица")
def hangman_start(ctx):
    hangman[ctx.chat] = [random.choice(WORDS), set(), 6]
    ctx.say(f"🪢 {'_ ' * len(hangman[ctx.chat][0])}\nПиши: буква а")


@command("буква")
def letter(ctx):
    game, ch = hangman.get(ctx.chat), ctx.args.lower().replace("ё", "е")
    if not game or len(ch) != 1 or ch in game[1]:
        return
    word, used, _ = game
    used.add(ch)
    if ch not in word:
        game[2] -= 1
    view = " ".join(c if c in used else "_" for c in word)
    if set(word) <= used:
        del hangman[ctx.chat]
        ctx.add("coins", 30)
        return ctx.say(f"🎉 {word}! {ctx.me} получает 30 монет.")
    if not game[2]:
        del hangman[ctx.chat]
        return ctx.say(f"💀 Не угадали. Слово: {word}")
    ctx.say(f"🪢 {view}\nОшибок осталось: {game[2]}")


@command("быки")
def bulls_start(ctx):
    codes[ctx.chat] = "".join(random.sample("0123456789", 4))
    ctx.say("🐂 Загадал 4 разные цифры. Пиши: код 1234. Приз 50 монет.")


@command("код")
def bulls(ctx):
    secret, guess_ = codes.get(ctx.chat), ctx.args
    if not secret or len(guess_) != 4 or not guess_.isdigit():
        return
    if guess_ == secret:
        del codes[ctx.chat]
        ctx.add("coins", 50)
        return ctx.say(f"🎯 {ctx.me} взломал код! +50 монет.")
    bull = sum(x == y for x, y in zip(guess_, secret))
    cow = len(set(guess_) & set(secret)) - bull
    ctx.say(f"🐂 {bull}  🐄 {max(cow, 0)}")
