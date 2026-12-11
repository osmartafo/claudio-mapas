"""anthropic falso. Las pruebas reemplazan Anthropic por un cliente simulado; si algo llega a la red, falla."""


class APIError(Exception):
    pass


class BadRequestError(APIError):
    pass


class AuthenticationError(APIError):
    pass


class _Flujo:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.respuesta


class _Mensajes:
    def __init__(self, dueno):
        self.dueno = dueno

    def _siguiente(self, params):
        self.dueno.pedidos.append(params)
        if not self.dueno.respuestas:
            raise RuntimeError("anthropic falso: las pruebas no deben llamar a la API real")
        return self.dueno.respuestas.pop(0)

    def stream(self, **params):
        return _Flujo(self._siguiente(params))

    def create(self, **params):
        return self._siguiente(params)


class Anthropic:
    """Cliente simulado. Solo responde lo que una prueba dejó en respuestas_globales; si no hay nada, truena."""
    respuestas_globales = []

    def __init__(self, api_key=None, **k):
        self.api_key = api_key
        self.pedidos = []
        self.respuestas = Anthropic.respuestas_globales
        self.messages = _Mensajes(self)
