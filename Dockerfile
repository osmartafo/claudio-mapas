FROM python:3.12-slim-bookworm
# libgl1-mesa-dri + libegl-mesa0: OpenGL por software (llvmpipe) para el motor diorama, sin pantalla por EGL;
# xvfb queda de respaldo por si EGL no levanta (story/diorama/render.py prueba EGL y si no arranca un Xvfb propio).
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libfontconfig1 libgl1 libegl1 \
        libgl1-mesa-dri libegl-mesa0 libgbm1 xvfb && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Chromium sin ventana para dibujar las escenas 3D (three.js)
RUN python -m playwright install --with-deps chromium && rm -rf /var/lib/apt/lists/*
COPY . .
# sin STORY_SALIDA: los videos van a /data/videos cuando hay volumen, para que sus botones sigan sirviendo tras actualizar
# el servidor enseña 48 núcleos aunque al bot le toquen 8: sin este tope numpy abre 48 hilos por proceso y tumba el bot
ENV OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2
ENV PYTHONUNBUFFERED=1 STORY_MOTOR=diorama STORY_CALIDAD=rapida
CMD ["python", "-m", "story.bot"]
