"""anthropic falso. Las pruebas reemplazan Anthropic por un cliente simulado; si algo llega a la red, falla."""


class APIError(Exception):
    pass


class BadRequestError(APIError):
    pass


class AuthenticationError(APIError):
    pass


class Anthropic:
    def __init__(self, *a, **k):
        raise RuntimeError("anthropic falso: las pruebas no deben llamar a la API real")
