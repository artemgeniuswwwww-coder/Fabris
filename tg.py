"""Минимальный клиент Telegram Bot API."""
import json
import time

import requests


class TelegramError(Exception):
    pass


class Telegram:
    def __init__(self, token):
        self.token = token
        self.base = f"https://api.telegram.org/bot{token}/"
        self.session = requests.Session()

    def call(self, method, **params):
        for _ in range(3):
            try:
                data = self.session.post(self.base + method, json=params, timeout=70).json()
            except (requests.RequestException, ValueError) as e:
                # в тексте ошибки есть URL с токеном, прячем его
                raise TelegramError(str(e).replace(self.token, "***")) from None
            if data.get("ok"):
                return data["result"]
            wait = data.get("parameters", {}).get("retry_after")
            if not wait:
                break
            time.sleep(wait)
        raise TelegramError(data.get("description", "неизвестная ошибка"))

    def photo(self, chat_id, png, caption, keyboard, **extra):
        data = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML",
                "reply_markup": json.dumps(keyboard), **extra}
        try:
            result = self.session.post(self.base + "sendPhoto", data=data,
                                       files={"photo": ("chart.png", png)}, timeout=70).json()
        except (requests.RequestException, ValueError) as e:
            raise TelegramError(str(e).replace(self.token, "***")) from None
        if not result.get("ok"):
            raise TelegramError(result.get("description", "неизвестная ошибка"))
