"""skia falso: cualquier atributo es un objeto que acepta todo. Solo sirve para importar los módulos."""


class _Todo:
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return _Todo()

    def __getattr__(self, nombre):
        return _Todo()

    def __enter__(self):
        return _Todo()

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return True


def __getattr__(nombre):
    return _Todo
