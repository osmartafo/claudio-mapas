"""python-telegram-bot falso: solo las clases que story/bot.py importa."""


class Update:
    pass


class InlineKeyboardButton:
    def __init__(self, text, callback_data=None, url=None, **k):
        self.text, self.callback_data, self.url = text, callback_data, url

    def __repr__(self):
        return f"Boton({self.text!r}, {self.callback_data!r})"


class InlineKeyboardMarkup:
    def __init__(self, inline_keyboard, **k):
        self.inline_keyboard = [list(f) for f in inline_keyboard]


class ReplyKeyboardMarkup:
    def __init__(self, keyboard, **k):
        self.keyboard = keyboard


class BotCommand:
    def __init__(self, command, description):
        self.command, self.description = command, description
