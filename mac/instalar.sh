#!/bin/bash
# Pone o actualiza el taller en esta Mac y lo abre. La clave ya guardada en el Llavero se conserva.
set -e
D="$HOME/Library/Application Support/STORY Taller/programa"; B="https://raw.githubusercontent.com/osmartafo/claudio-mapas/main/mac"
mkdir -p "$D"
for f in taller_mac.py escena_blender.py instalar.sh; do curl -fsSL "$B/$f" -o "$D/$f.nuevo"; done
for f in taller_mac.py escena_blender.py instalar.sh; do mv "$D/$f.nuevo" "$D/$f"; done
printf '#!/bin/bash\nbash "%s/instalar.sh" || python3 "%s/taller_mac.py"\n' "$D" "$D" > "$HOME/Desktop/Abrir taller.command"
chmod +x "$HOME/Desktop/Abrir taller.command"
pkill -f taller_mac.py || true
echo "Taller actualizado. Deja esta ventana abierta."
exec python3 "$D/taller_mac.py" </dev/tty
