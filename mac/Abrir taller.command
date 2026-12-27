#!/bin/bash
cd "$(dirname "$0")" || exit 1
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Falta una pieza de Apple. Acepta la ventana que se abre, espera a que termine y vuelve a abrir el taller."
  xcode-select --install; exit 1
fi
exec python3 taller_mac.py
