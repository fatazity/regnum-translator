# Regnum Chat Translator

**Español** · [English](docs/README.en.md) · [Deutsch](docs/README.de.md) · [Português](docs/README.pt.md) · [繁體中文](docs/README.zh-TW.md)

Lee el chat de Champions of Regnum directamente de la pantalla, le pasa OCR
y lo traduce en una ventana pequeña que se queda encima del juego. También
traduce lo que quieres decir y lo deja en el portapapeles.

Solo lee la pantalla: no toca la memoria del juego, ni los paquetes de red,
ni sus ficheros.

![El traductor junto al juego](docs/app-window.png)

Para configurarlo se marcan dos rectángulos sobre el juego: verde para el
texto del chat, amarillo para la barra de pestañas.

![Seleccionar el área de chat y la barra de pestañas](docs/area-selection.png)

---

### Plataformas

| | Captura | Estado |
|---|---|---|
| Linux / XWayland (GNOME, KDE Wayland) | `x11window` | verificado |
| Linux / X11 | `mss` o `x11window` | funciona |
| Windows | `mss` | **sin verificar en hardware real** |
| Linux / ventana Wayland nativa | ninguna | no soportado |

En Wayland, `mss` devuelve una imagen negra y el D-Bus de captura de GNOME
responde `AccessDenied`, así que se lee directamente la ventana XWayland.

En reposo consume alrededor del 1 % de un núcleo, y baja al 0,3 % cuando el
chat lleva un rato quieto. El OCR solo corre cuando el panel cambió.

---

### Qué hace

El chat del juego se lee de la pantalla con OCR y se traduce al idioma que
elijas. La ventana se queda encima del juego. En la pestaña **Compose**
escribes lo que quieres decir, se traduce y queda en el portapapeles para
pegarlo en el chat.

No se traducen los nombres de quien habla, los objetos entre corchetes ni los
nombres propios del juego (Alsius, Syrtis, Ignis, los fuertes y castillos),
porque un nombre traducido no le sirve a nadie en el mercado.

### Requisitos

- Python 3.10 o posterior
- Tesseract OCR, con el paquete de tu idioma
- Linux con X11 o XWayland, o Windows

```bash
# Debian / Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng
```

### Instalación

```bash
git clone https://github.com/fatazity/regnum-translator.git
cd regnum-translator
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

En Windows: `py -m venv venv` y después
`venv\Scripts\python -m pip install -r requirements.txt`.

### Uso

Con el juego abierto:

```bash
./run.sh            # Linux / macOS
run.bat             # Windows
```

La primera vez hay que marcar dos rectángulos. Pulsa **Re-select areas**:

1. **Verde — el texto del chat.** Sin la barra de pestañas de arriba y sin la
   línea de entrada de abajo. Pulsa la tecla de chat (T) antes de seleccionar,
   para ver dónde está esa línea.
2. **Amarillo — la barra de pestañas**, con sus bordes superior e inferior. El
   borde inferior es lo que identifica la pestaña activa.

Después, la correlación aparece en la barra de estado: por encima de 0,85 está
bien.

### Ajustes

Todo se guarda solo, en `config.json`.

| Zona | Para qué |
|---|---|
| Motores de traducción | Orden de la cadena, claves de API, botón de prueba por motor |
| Comportamiento | Intervalo, idioma de origen, qué conservar sin traducir |
| OCR | Paquete de idioma de Tesseract |
| Glosario | Nombres que nunca se traducen |

### Motores

Se prueban en orden; el que no esté configurado se salta.

| Motor | Clave | Límite |
|---|---|---|
| `google_free` | no | sin documentar, limita por IP (429) |
| `deepl` | sí | plan gratuito mensual |
| `google_cloud` | sí | primeros 500 000 caracteres al mes gratis |
| `libretranslate` | la de tu instancia | el que pongas |
| `mymemory` | no | 5000 caracteres al día, 50 000 con correo |

Cada motor tiene un botón **testar** que envía una frase y enseña la respuesta,
así no hace falta fiarse de esta tabla.

### Límites

- La traducción **no vuelve al juego**: el juego no tiene API. Lo tuyo se copia
  al portapapeles y lo pegas a mano.
- El OCR no es perfecto, sobre todo con letra pequeña o fondo claro.
- Si arrastras una ventana del juego encima del chat, la lectura se pausa sola
  hasta que lo destapes.

### Problemas comunes

- **«panel de chat no visible»** — algo lo tapa; se reanuda solo al destaparlo.
  Si no hay nada encima y el aviso persiste, vuelve a marcar las áreas.
- **Líneas sin sentido** — el rectángulo verde incluye la barra de pestañas o la
  línea de entrada. Pulsa la tecla de chat (T) y vuelve a marcarlo.
- **«Google throttled»** — el punto de acceso gratuito limita por IP. Se pasa al
  siguiente motor y reintenta solo; si es constante, añade una clave de API.
- **Acentos mal leídos** — instala el paquete de Tesseract de ese idioma y
  selecciónalo en OCR (`spa+eng` en vez de `eng`).

---

## Créditos

Idea de la comunidad de OverWulf: **Qanar** hizo el primer traductor (2024)
y **Ben** le añadió el OCR (2025). Esta es una implementación independiente.
