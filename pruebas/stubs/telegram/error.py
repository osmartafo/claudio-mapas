class TelegramError(Exception):
    pass


class NetworkError(TelegramError):
    pass


class BadRequest(NetworkError):
    pass
