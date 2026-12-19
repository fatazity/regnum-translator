# Regnum Chat Translator

[Español](../README.md) · [English](README.en.md) · **Deutsch** · [Português](README.pt.md) · [繁體中文](README.zh-TW.md)

Liest das Chatfenster von Champions of Regnum vom Bildschirm, lässt OCR
darüber laufen und übersetzt es in ein kleines Fenster, das oben bleibt.
Übersetzt auch, was du sagen willst, und legt es in die Zwischenablage.

Nur Bildschirminhalt — kein Speicherzugriff, keine Pakete, keine Spieldateien.

![Der Übersetzer neben dem Spiel](app-window.png)

Zum Einrichten zieht man zwei Rahmen über das Spiel: grün für den Chattext,
gelb für die Reiterleiste.

![Chatbereich und Reiterleiste wählen](area-selection.png)

---

### Plattformen

| | Aufnahme | Status |
|---|---|---|
| Linux / XWayland (GNOME, KDE Wayland) | `x11window` | geprüft |
| Linux / X11 | `mss` oder `x11window` | funktioniert |
| Windows | `mss` | **nicht auf echter Hardware geprüft** |
| Linux / reines Wayland-Fenster | keine | nicht unterstützt |

Unter Wayland liefert `mss` ein schwarzes Bild und der GNOME-D-Bus antwortet
`AccessDenied`; deshalb wird das XWayland-Fenster direkt gelesen.

Im Leerlauf etwa 1 % eines Kerns, nach ruhigem Chat 0,3 %. OCR läuft nur,
wenn sich das Panel geändert hat.

---

### Was es macht

Das Chatfenster des Spiels wird per OCR vom Bildschirm gelesen und in die
gewählte Sprache übersetzt, in einem Fenster das oben bleibt. Im Reiter
**Verfassen** wird der eigene Text übersetzt und in die Zwischenablage gelegt.

Sprechernamen, Gegenstände in eckigen Klammern und die Eigennamen des Spiels
(Alsius, Syrtis, Ignis, Forts und Burgen) bleiben unübersetzt — ein übersetzter
Gegenstandsname passt im Handel zu nichts.

### Voraussetzungen

- Python 3.10 oder neuer
- Tesseract OCR mit den benötigten Sprachpaketen
- Linux mit X11 oder XWayland, oder Windows

```bash
# Debian / Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-deu tesseract-ocr-eng
```

### Installation

```bash
git clone https://github.com/fatazity/regnum-translator.git
cd regnum-translator
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

Unter Windows: `py -m venv venv`, dann
`venv\Scripts\python -m pip install -r requirements.txt`.

### Benutzung

Bei laufendem Spiel:

```bash
./run.sh            # Linux / macOS
run.bat             # Windows
```

Beim ersten Start zwei Rahmen ziehen, über **Bereiche neu wählen**:

1. **Grün — der Chattext.** Ohne die Reiterleiste darüber und ohne die
   Eingabezeile darunter. Vorher die Chat-Taste (T) drücken, damit diese Zeile
   sichtbar ist.
2. **Gelb — die Reiterleiste** samt oberem und unterem Rand. Der untere Rand
   verrät, welcher Reiter aktiv ist.

Die Statusleiste zeigt danach die Korrelation; über 0,85 ist gut.

### Dienste

Werden der Reihe nach versucht, nicht eingerichtete übersprungen. Jeder hat
einen **testen**-Knopf, der einen Satz hinschickt und die Antwort zeigt.

| Dienst | Schlüssel | Kontingent |
|---|---|---|
| `google_free` | nein | undokumentiert, drosselt pro IP |
| `deepl` | ja | kostenlose Stufe, monatlich |
| `google_cloud` | ja | erste 500 000 Zeichen monatlich frei |
| `libretranslate` | eigene Instanz | selbst bestimmt |
| `mymemory` | nein | 5000 Zeichen/Tag, 50000 mit E-Mail |

### Grenzen

- Übersetzungen lassen sich **nicht ins Spiel zurückschicken** — es gibt keine
  Schnittstelle. Eigener Text landet in der Zwischenablage.
- OCR ist nicht fehlerfrei, besonders bei kleiner Schrift.
- Liegt ein anderes Spielfenster über dem Chat, pausiert das Lesen von selbst.

### Fehlerbehebung

- **„Chat-Panel nicht sichtbar“** — etwas liegt davor; das Lesen läuft von selbst
  weiter. Bleibt die Meldung ohne Fenster davor, Bereiche neu wählen.
- **Unsinnige Zeilen** — der grüne Rahmen enthält die Reiterleiste oder die
  Eingabezeile. Chat-Taste (T) drücken und neu wählen.
- **„Google gedrosselt“** — der kostenlose Endpunkt drosselt pro IP. Die Kette
  weicht aus und versucht es erneut; bei Dauerzustand einen API-Schlüssel setzen.
- **Falsche Umlaute** — das Tesseract-Paket der Sprache installieren und unter
  OCR auswählen (`deu+eng` statt `eng`).

---

## Dank

Idee aus der OverWulf-Gemeinschaft: **Qanar** baute den ersten Übersetzer (2024),
**Ben** ergänzte das OCR (2025). Dies ist eine eigenständige Umsetzung.
