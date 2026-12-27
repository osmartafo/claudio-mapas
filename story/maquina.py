"""Cuánta máquina hay de verdad. En Railway el sistema enseña los núcleos del servidor entero (48), pero al bot le
tocan 8 y 8 GB: lanzar procesos según lo que se ve lo deja sin hilos ni memoria y se cae el bot completo."""
import os

TOPE = 8  # sin límite declarado en el contenedor, nunca se cuentan más núcleos que estos
GB_POR_DIBUJANTE = 1.6


def _lee(ruta):
    try:
        with open(ruta) as f:
            return f.read().split()
    except OSError:
        return []


def nucleos():
    try:
        n = len(os.sched_getaffinity(0))
    except AttributeError:
        n = os.cpu_count() or 2
    cuota = _lee("/sys/fs/cgroup/cpu.max")
    if len(cuota) == 2 and cuota[0] != "max":
        n = min(n, max(1, int(cuota[0]) // int(cuota[1])))
    return max(1, min(n, TOPE))


def memoria_gb():
    """Límite de memoria del contenedor en GB, o None si no lo declara."""
    m = _lee("/sys/fs/cgroup/memory.max")
    return int(m[0]) / 1024 ** 3 if m and m[0].isdigit() else None


def dibujantes(tope=4):
    """Procesos de dibujo a la vez: uno por cada 2 núcleos, los que quepan en memoria y nunca más de `tope`."""
    gb = memoria_gb()
    caben = int((gb - 1.5) / GB_POR_DIBUJANTE) if gb else tope
    return max(1, min(nucleos() // 2, caben, tope))
