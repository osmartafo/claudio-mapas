class _Filtro:
    def __or__(self, o):
        return self

    def __and__(self, o):
        return self

    def __invert__(self):
        return self


class filters:
    TEXT = COMMAND = VOICE = AUDIO = _Filtro()


class ContextTypes:
    DEFAULT_TYPE = object


class Application:
    @staticmethod
    def builder():
        raise RuntimeError("telegram falso: no se arranca el bot en las pruebas")


class CommandHandler:
    def __init__(self, *a, **k):
        self.args = a


class MessageHandler(CommandHandler):
    pass


class CallbackQueryHandler(CommandHandler):
    pass
