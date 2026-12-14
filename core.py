"""Общие вещи для всех модулей: контекст сообщения и регистрация команд."""
import html
import re
import time
from datetime import datetime, timezone

COMMANDS = {}
ANONYMOUS_ADMIN = 1087968824


RANKS = ["участник", "мл. модератор", "модератор", "ст. модератор", "админ", "создатель"]
MENTION = re.compile(r"(?<!\S)(@\w{3,32}|id\d{5,})(?!\S)")


def command(*names, rank=0, target=False):
    """rank — минимальный ранг по умолчанию, target — команда применяется к человеку."""
    def wrap(func):
        func.key, func.rank, func.target = names[0], rank, target
        for name in names:
            COMMANDS[name] = func
        return func
    return wrap


def link(user_id, name):
    return f'<a href="tg://user?id={user_id}">{html.escape(name or "без имени")}</a>'


class Ctx:
    def __init__(self, tg, db, msg, cmd="", args=""):
        self.tg, self.db, self.msg = tg, db, msg
        self.cmd, self.args = cmd, args
        self.chat = msg["chat"]["id"]
        self.user = msg["from"]
        self.uid = self.user["id"]
        reply = msg.get("reply_to_message")
        # в темах форума "ответ" на служебное сообщение темы не считается
        if reply and "forum_topic_created" in reply:
            reply = None
        self.target = reply["from"] if reply and "from" in reply else None
        self.members = {}

    @property
    def me(self):
        return link(self.uid, self.user.get("first_name"))

    def say(self, text, **extra):
        if self.msg.get("is_topic_message"):
            extra.setdefault("message_thread_id", self.msg["message_thread_id"])
        return self.tg.call("sendMessage", chat_id=self.chat, text=text[:4000],
                            parse_mode="HTML",
                            link_preview_options={"is_disabled": True}, **extra)

    def ensure(self, user):
        if user.get("username"):  # ник мог перейти к другому человеку
            self.db.run("UPDATE users SET username=NULL WHERE chat_id=? AND lower(username)=? AND user_id<>?",
                        (self.chat, user["username"].lower(), user["id"]))
        now = int(time.time())
        self.db.run(
            "INSERT INTO users(chat_id,user_id,name,username,first_seen,last_active) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET name=excluded.name, username=excluded.username, "
            "last_active=excluded.last_active",
            (self.chat, user["id"], user.get("first_name", ""), user.get("username"), now, now))

    def get(self, field, user_id=None):
        return self.db.one(f"SELECT {field} FROM users WHERE chat_id=? AND user_id=?",
                           (self.chat, user_id or self.uid))[0]

    def add(self, field, delta, user_id=None):
        self.db.run(f"UPDATE users SET {field}={field}+? WHERE chat_id=? AND user_id=?",
                    (delta, self.chat, user_id or self.uid))

    def put(self, field, value, user_id=None):
        self.db.run(f"UPDATE users SET {field}=? WHERE chat_id=? AND user_id=?",
                    (value, self.chat, user_id or self.uid))

    def name_of(self, user_id):
        row = self.db.one("SELECT name FROM users WHERE chat_id=? AND user_id=?",
                          (self.chat, user_id))
        return link(user_id, row[0] if row else "кто-то")

    def member(self, user_id):
        if user_id not in self.members:
            self.members[user_id] = self.tg.call("getChatMember", chat_id=self.chat, user_id=user_id)
        return self.members[user_id]

    def stored_rank(self, user_id):
        row = self.db.one("SELECT level FROM ranks WHERE chat_id=? AND user_id=?", (self.chat, user_id))
        return row[0] if row else 0

    def rank(self, user_id=None):
        user_id = user_id or self.uid
        sender = self.msg.get("sender_chat")
        if user_id == ANONYMOUS_ADMIN and sender and sender["id"] == self.chat:
            return 4
        member = self.member(user_id)
        if member["status"] == "creator":
            return 5
        level = self.stored_rank(user_id)
        if member["status"] == "administrator" and member.get("can_restrict_members"):
            level = max(level, 4)
        return level

    def required(self, func):
        row = self.db.one("SELECT level FROM access WHERE chat_id=? AND cmd=?", (self.chat, func.key))
        return row[0] if row and func.key != "доступ" else func.rank

    def resolve(self):
        """Цель из @ника, упоминания или id важнее ответа. False — указан неизвестный человек."""
        text = self.msg.get("text", "").encode("utf-16-le")
        for e in self.msg.get("entities", []):
            if e["type"] == "text_mention":
                raw = text[e["offset"] * 2:(e["offset"] + e["length"]) * 2].decode("utf-16-le")
                self.target = e["user"]
                self.args = self.args.replace(raw, "", 1).strip()
                return True
        found = MENTION.search(self.args)
        if not found:
            return True
        token = found[1]
        self.args = (self.args[:found.start()] + self.args[found.end():]).strip()
        if token.startswith("@"):
            row = self.db.one("SELECT user_id,name FROM users WHERE chat_id=? AND lower(username)=?",
                              (self.chat, token[1:].lower()))
        else:
            row = (int(token[2:]), token)
        if row:
            user = self.member(row[0]).get("user") or {"id": row[0], "first_name": row[1],
                                                      "username": token[1:]}
            if not token.startswith("@") or user.get("username", "").lower() == token[1:].lower():
                self.target = user
                return True
        self.say(f"Не знаю {html.escape(token)}. Пусть этот человек напишет что-нибудь в чат.")
        return False

    def cooldown(self, field, seconds):
        """0, если можно (и отметить), иначе сколько секунд ждать."""
        now = int(time.time())
        left = self.get(field) + seconds - now
        if left > 0:
            return left
        self.put(field, now)
        return 0
