"""Общие вещи для всех модулей: контекст сообщения и регистрация команд."""
import html
import time

COMMANDS = {}
ANONYMOUS_ADMIN = 1087968824


def command(*names):
    def wrap(func):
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
        self.db.run(
            "INSERT INTO users(chat_id,user_id,name,username) VALUES(?,?,?,?) "
            "ON CONFLICT(chat_id,user_id) DO UPDATE SET name=excluded.name, username=excluded.username",
            (self.chat, user["id"], user.get("first_name", ""), user.get("username")))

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

    def is_admin(self, user_id=None):
        user_id = user_id or self.uid
        sender = self.msg.get("sender_chat")
        if user_id == ANONYMOUS_ADMIN and sender and sender["id"] == self.chat:
            return True
        member = self.tg.call("getChatMember", chat_id=self.chat, user_id=user_id)
        return member["status"] in ("creator", "administrator")

    def can(self, right):
        sender = self.msg.get("sender_chat")
        if self.uid == ANONYMOUS_ADMIN and sender and sender["id"] == self.chat:
            return True
        member = self.tg.call("getChatMember", chat_id=self.chat, user_id=self.uid)
        return member["status"] == "creator" or bool(member.get(right))

    def cooldown(self, field, seconds):
        """0, если можно (и отметить), иначе сколько секунд ждать."""
        now = int(time.time())
        left = self.get(field) + seconds - now
        if left > 0:
            return left
        self.put(field, now)
        return 0
