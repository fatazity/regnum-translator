#!/usr/bin/env python3
"""Champions of Regnum chat OCR translator.

Captures the in-game chat box, runs OCR over it and translates new lines.

Capture backends
----------------
mss         grabs a screen region. Fast, cross platform, but returns black
            frames on Wayland compositors that block screen reads.
x11window   grabs the game's X11 window directly via XGetImage. Works under
            XWayland (where mss is blank) and makes the region window-relative,
            so moving the window no longer breaks the coordinates.

"auto" probes mss first and falls back to x11window when the frame is blank.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import queue
import sys
import threading
import time
import tkinter as tk
import re
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from tkinter import scrolledtext, ttk

from PIL import Image, ImageEnhance, ImageOps

CONFIG_PATH = Path(__file__).with_name("config.json")


def set_profile(name: str) -> None:
    """Point config and template at a named pair of files.

    A separate calibration needs its own geometry and template; sharing one
    config.json would have two instances overwriting each other.
    """
    global CONFIG_PATH, TEMPLATE_PATH
    safe = "".join(c for c in name if c.isalnum() or c in "-_") or "default"
    CONFIG_PATH = Path(__file__).with_name(f"config-{safe}.json")
    TEMPLATE_PATH = CONFIG_PATH.with_name(f"tabbar-{safe}.png")

# Offered in the UI pickers. Any Google language code works if typed in by
# hand, so this is a shortlist, not a limit. Sorted by code and shown code
# first: sorting the native names would be meaningless across scripts, since
# Latin, Cyrillic, Hangul and CJK only order by codepoint, and for CJK that is
# radical order, not stroke count -- 简 would land before 繁.
LANGUAGES = sorted([
    ("ar", "العربية"), ("cs", "Čeština"), ("de", "Deutsch"), ("en", "English"),
    ("es", "Español"), ("fr", "Français"), ("hu", "Magyar"), ("id", "Indonesia"),
    ("it", "Italiano"), ("ja", "日本語"), ("ko", "한국어"), ("nl", "Nederlands"),
    ("pl", "Polski"), ("pt", "Português"), ("ro", "Română"), ("ru", "Русский"),
    ("sv", "Svenska"), ("th", "ไทย"), ("tr", "Türkçe"), ("uk", "Українська"),
    ("vi", "Tiếng Việt"), ("zh-CN", "简体中文"), ("zh-TW", "繁體中文"),
])


LANG_SEP = "  \u2014  "


def lang_label(code: str) -> str:
    for c, name in LANGUAGES:
        if c == code:
            return f"{c}{LANG_SEP}{name}"
    return code


def lang_code(label: str) -> str:
    """Accept either a picked label or a raw code typed by hand."""
    label = label.strip()
    if LANG_SEP in label:
        return label.split(LANG_SEP, 1)[0].strip()
    # Tolerate the older "Name (code)" shape still sitting in a combobox.
    if label.endswith(")") and "(" in label:
        return label[label.rindex("(") + 1 : -1].strip()
    return label.split()[0] if label else label



# ----------------------------------------------------------------------
# UI STRINGS
# ----------------------------------------------------------------------
UI_LANGUAGES = sorted([("de", "Deutsch"), ("en", "English"), ("es", "Español"),
                       ("pt", "Português"), ("zh-TW", "繁體中文")])

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "auto_translate": "Auto", "translate_now": "Translate now",
        "clear": "Clear", "repick": "Re-select areas", "on_top": "On top",
        "chat_to": "Chat to:", "my_text_to": "My text to:", "ui_lang": "UI:",
        "starting": "Starting…", "detected": "detected: {lang}",
        "translate_tabs": "Translate tabs:",
        "no_tabbar_yet": "Tab bar not calibrated — press \u201cRe-select areas\u201d",
        "my_message": "My message \u2192 {lang}",
        "translate_copy": "Translate & copy (Ctrl+Enter)",
        "translating": "translating…", "copied": "copied to clipboard",
        "capturing": "capturing a frame…", "repicked": "Re-selected",
        "repicked_score": "Re-selected: correlation {score:.3f} ({verdict})",
        "pick_cancelled": "Cancelled, nothing changed",
        "langs_changed": "Language set to {target} (outgoing {outgoing})",
        "stable": "solid", "usable": "usable", "too_low": "too low, re-select",
        "cannot_capture": "cannot capture", "anchor_on": " / tab anchor on",
        "anchor_off": " / no tab template",
        "window_reacquired": "re-acquired the game window",
        "capture_failed": "capture failed: {err}", "ocr_failed": "OCR failed: {err}",
        "no_new_messages": "no new messages ({tab})",
        "tabbar_not_found": "tab bar not found (score {score:.2f}). The panel may "
                            "have moved outside the search range, or the template "
                            "is poorly framed — re-select the areas.",
        "translate_failed": "[translation failed: {err}]",
        "anchor_recovered": "tab bar moved {dy:+d}px, re-anchored",
        "pick_detail_chat": 'Only the message text. Leave out the tab bar above it and the input line below it — press the chat key (T) first so you can see where that line is, otherwise your own half-typed words get translated as you type.',
        "pick_detail_tabbar": 'The whole strip, including its top and bottom edges. The bottom edge is how the selected tab is identified.',
        "pick_footer": 'Drag with the left mouse button  ·  Esc to cancel  ·  a click without dragging is ignored',
        "pick_of": 'step {n} of 2',
        "tab_chat": 'Chat',
        "tab_compose": 'Compose',
        "engine": 'engine: {name}',
        "engine_none": 'engine: —',
        "engine_cooldown": 'Google throttled, {secs}s',
        "tabs_overflow": "tab bar is full — names past the right edge cannot be read",
        "tabs_hint": "(right-click to remove)",
        "tab_removed": "removed {name} from the filter list",
        "tab_settings": 'Settings',
        "sec_backends": 'Translation backends',
        "sec_behaviour": 'Behaviour',
        "sec_ocr": 'OCR',
        "sec_glossary": 'Glossary (one per line)',
        "save": 'Save',
        "reload_cfg": 'Reload',
        "saved": 'settings saved',
        "chain_order": 'order, comma separated',
        "get_key": "get a key \u2197",
        "tabs_hint2": "(double-click to rename, right-click to remove)",
        "rename_tab": "Rename tab",
        "autosave_hint": "changes save themselves",
        "test": "test",
        "testing": "testing\u2026",
        "not_configured": "not configured",
        "anchor_lost": "chat panel not visible (match {score:.2f}) \u2014 paused",
        "anchor_lost_long": "still cannot find the chat panel. If nothing is covering it, re-select the areas.",
        "anchor_back": "chat panel found again",
        "ocr_lang_hint": "installed packs; more via your package manager",
        "step_chat": "the chat text area (not the tab bar)",
        "step_tabbar": "the tab bar strip (include its top and bottom edges)",
        "pick_title": "Select the chat area and the tab bar",
        "pick_step": "[{n}/2] drag a box around {what}",
    },
    "zh-TW": {
        "auto_translate": "自動翻譯", "translate_now": "立即翻譯",
        "clear": "清除", "repick": "重新框選", "on_top": "置頂",
        "chat_to": "聊天翻成:", "my_text_to": "我說的話翻成:", "ui_lang": "介面:",
        "starting": "啟動中…", "detected": "偵測: {lang}",
        "translate_tabs": "翻譯頁籤:",
        "no_tabbar_yet": "尚未框選頁籤列 — 按「重新框選」",
        "my_message": "我要說的話 \u2192 {lang}",
        "translate_copy": "翻譯並複製 (Ctrl+Enter)",
        "translating": "翻譯中…", "copied": "已複製到剪貼簿",
        "capturing": "擷取畫面中…", "repicked": "已重新框選",
        "repicked_score": "已重新框選：相關係數 {score:.3f}（{verdict}）",
        "pick_cancelled": "取消框選，設定未變更",
        "langs_changed": "語言已改為 {target}（送出 {outgoing}）",
        "stable": "很穩", "usable": "勉強可用", "too_low": "過低，請重框",
        "cannot_capture": "無法擷取畫面", "anchor_on": " / 頁籤錨定開啟",
        "anchor_off": " / 無頁籤樣板",
        "window_reacquired": "重新取得遊戲視窗",
        "capture_failed": "擷取失敗: {err}", "ocr_failed": "OCR 失敗: {err}",
        "no_new_messages": "沒有新訊息（{tab}）",
        "tabbar_not_found": "找不到頁籤列 (score {score:.2f})。"
                            "聊天面板可能被移到搜尋範圍外，或樣板框得不好，請重新框選。",
        "translate_failed": "[翻譯失敗: {err}]",
        "anchor_recovered": "頁籤列移動了 {dy:+d}px，已自動重新對位",
        "pick_detail_chat": '只框訊息文字。上面的頁籤列不要含，下面的輸入列也不要——先按聊天鍵（T）叫出輸入列才看得到它在哪，否則你自己邊打字會邊被翻譯。',
        "pick_detail_tabbar": '整條框起來，上下邊框都要含到。底部那條邊是判斷哪個頁籤被選中的依據。',
        "pick_footer": '按住滑鼠左鍵拖曳  ·  Esc 取消  ·  只點一下不拖曳會被忽略',
        "pick_of": '第 {n} 步，共 2 步',
        "tab_chat": '聊天翻譯',
        "tab_compose": '手動輸入',
        "engine": '引擎: {name}',
        "engine_none": '引擎: —',
        "engine_cooldown": 'Google 冷卻中 {secs}s',
        "tabs_overflow": "頁籤列已滿，右緣之後的名稱讀不到",
        "tabs_hint": "（右鍵移除）",
        "tab_removed": "已從過濾清單移除 {name}",
        "tab_settings": '設定',
        "sec_backends": '翻譯後端',
        "sec_behaviour": '行為',
        "sec_ocr": 'OCR',
        "sec_glossary": '專有名詞表（一行一個）',
        "save": '儲存',
        "reload_cfg": '重新載入',
        "saved": '設定已儲存',
        "chain_order": '順序，逗號分隔',
        "get_key": "取得金鑰 \u2197",
        "tabs_hint2": "（雙擊改名，右鍵移除）",
        "rename_tab": "重新命名頁籤",
        "autosave_hint": "改了就會自動儲存",
        "test": "測試",
        "testing": "測試中…",
        "not_configured": "未設定",
        "anchor_lost": "看不到聊天面板（比對 {score:.2f}）— 暫停讀取",
        "anchor_lost_long": "一直找不到聊天面板。如果沒有東西擋著，請重新框選。",
        "anchor_back": "重新找到聊天面板",
        "ocr_lang_hint": "已安裝的語言包；要更多請用套件管理員裝",
        "step_chat": "聊天文字區（不含頁籤列）",
        "step_tabbar": "頁籤列那一條（含上下邊框）",
        "pick_title": "框選聊天區與頁籤列",
        "pick_step": "[{n}/2] 拖曳框出{what}",
    },
    "pt": {
        'auto_translate': 'Auto',
        'translate_now': 'Traduzir agora',
        'clear': 'Limpar',
        'repick': 'Reselecionar áreas',
        'on_top': 'Sempre visível',
        'chat_to': 'Chat para:',
        'my_text_to': 'Meu texto para:',
        'ui_lang': 'Interface:',
        'starting': 'A iniciar…',
        'detected': 'detetado: {lang}',
        'translate_tabs': 'Traduzir separadores:',
        'no_tabbar_yet': 'Separadores não calibrados — carregue em «Reselecionar áreas»',
        'my_message': 'A minha mensagem → {lang}',
        'translate_copy': 'Traduzir e copiar (Ctrl+Enter)',
        'translating': 'a traduzir…',
        'copied': 'copiado para a área de transferência',
        'capturing': 'a capturar…',
        'repicked': 'Reselecionado',
        'repicked_score': 'Reselecionado: correlação {score:.3f} ({verdict})',
        'pick_cancelled': 'Cancelado, nada alterado',
        'langs_changed': 'Idioma: {target} (saída {outgoing})',
        'stable': 'sólido',
        'usable': 'utilizável',
        'too_low': 'demasiado baixo, repita',
        'cannot_capture': 'não é possível capturar',
        'anchor_on': ' / âncora ativa',
        'anchor_off': ' / sem modelo',
        'window_reacquired': 'janela do jogo recuperada',
        'capture_failed': 'falha na captura: {err}',
        'ocr_failed': 'falha de OCR: {err}',
        'no_new_messages': 'sem mensagens novas ({tab})',
        'tabbar_not_found': 'barra de separadores não encontrada (score {score:.2f}). Reselecione as áreas.',
        'translate_failed': '[falha na tradução: {err}]',
        'anchor_recovered': 'barra moveu-se {dy:+d}px, reancorada',
        'pick_detail_chat': 'Apenas o texto das mensagens. Deixe de fora a barra de separadores acima e a linha de entrada abaixo: carregue na tecla de chat (T) antes, para ver onde está.',
        'pick_detail_tabbar': 'A faixa inteira, incluindo as margens superior e inferior. A margem inferior identifica o separador ativo.',
        'pick_footer': 'Arraste com o botão esquerdo  ·  Esc cancela  ·  um clique sem arrastar é ignorado',
        'pick_of': 'passo {n} de 2',
        'tab_chat': 'Chat',
        'tab_compose': 'Escrever',
        'engine': 'motor: {name}',
        'engine_none': 'motor: —',
        'engine_cooldown': 'Google limitado, {secs}s',
        'tabs_overflow': 'barra cheia — os nomes após a margem direita não são legíveis',
        'tabs_hint': '(clique direito para remover)',
        'tab_removed': '{name} removido da lista',
        'tab_settings': 'Definições',
        'sec_backends': 'Motores de tradução',
        'sec_behaviour': 'Comportamento',
        'sec_ocr': 'OCR',
        'sec_glossary': 'Glossário (um por linha)',
        'save': 'Guardar',
        'reload_cfg': 'Recarregar',
        'saved': 'definições guardadas',
        'chain_order': 'ordem, separada por vírgulas',
        'get_key': 'obter chave ↗',
        'tabs_hint2': '(duplo clique renomeia, clique direito remove)',
        'rename_tab': 'Renomear separador',
        'autosave_hint': 'as alterações guardam-se sozinhas',
        'test': 'testar',
        'testing': 'a testar…',
        'not_configured': 'não configurado',
        'anchor_lost': 'painel de chat não visível ({score:.2f}) — em pausa',
        'anchor_lost_long': 'continua sem encontrar o painel. Se nada o tapar, reselecione as áreas.',
        'anchor_back': 'painel de chat reencontrado',
        'ocr_lang_hint': 'pacotes instalados; mais através do gestor de pacotes',
        'step_chat': 'a área de texto do chat (sem a barra de separadores)',
        'step_tabbar': 'a barra de separadores (incluindo as margens)',
        'pick_title': 'Selecione a área de chat e a barra de separadores',
        'pick_step': '[{n}/2] arraste um retângulo sobre {what}',
    },
    "es": {
        "auto_translate": "Auto", "translate_now": "Traducir ahora",
        "clear": "Limpiar", "repick": "Re-seleccionar áreas", "on_top": "Encima",
        "chat_to": "Chat a:", "my_text_to": "Mi texto a:", "ui_lang": "Interfaz:",
        "starting": "Iniciando…", "detected": "detectado: {lang}",
        "translate_tabs": "Traducir pestañas:",
        "no_tabbar_yet": "Pestañas sin calibrar — pulsa «Re-seleccionar áreas»",
        "my_message": "Mi mensaje \u2192 {lang}",
        "translate_copy": "Traducir y copiar (Ctrl+Enter)",
        "translating": "traduciendo…", "copied": "copiado al portapapeles",
        "capturing": "capturando…", "repicked": "Re-seleccionado",
        "repicked_score": "Re-seleccionado: correlación {score:.3f} ({verdict})",
        "pick_cancelled": "Cancelado, sin cambios",
        "langs_changed": "Idioma: {target} (salida {outgoing})",
        "stable": "sólido", "usable": "usable", "too_low": "muy bajo, repite",
        "cannot_capture": "no se puede capturar", "anchor_on": " / anclaje activo",
        "anchor_off": " / sin plantilla",
        "window_reacquired": "ventana del juego recuperada",
        "capture_failed": "fallo al capturar: {err}", "ocr_failed": "fallo de OCR: {err}",
        "no_new_messages": "sin mensajes nuevos ({tab})",
        "tabbar_not_found": "no se encuentra la barra de pestañas (score {score:.2f}). "
                            "Vuelve a seleccionar las áreas.",
        "translate_failed": "[fallo de traducción: {err}]",
        "anchor_recovered": "la barra se movió {dy:+d}px, reanclada",
        "pick_detail_chat": 'Solo el texto de los mensajes. Deja fuera la barra de pestañas y la línea de entrada de abajo: pulsa la tecla de chat (T) antes para verla.',
        "pick_detail_tabbar": 'La tira entera, con sus bordes superior e inferior. El borde inferior es lo que identifica la pestaña activa.',
        "pick_footer": 'Arrastra con el botón izquierdo  ·  Esc para cancelar  ·  un clic sin arrastrar se ignora',
        "pick_of": 'paso {n} de 2',
        "tab_chat": 'Chat',
        "tab_compose": 'Redactar',
        "engine": 'motor: {name}',
        "engine_none": 'motor: —',
        "engine_cooldown": 'Google limitado, {secs}s',
        "tabs_overflow": "barra de pestañas llena; no se leen los nombres del borde",
        "tabs_hint": "(clic derecho para quitar)",
        "tab_removed": "{name} quitado de la lista",
        "tab_settings": 'Ajustes',
        "sec_backends": 'Motores de traducción',
        "sec_behaviour": 'Comportamiento',
        "sec_ocr": 'OCR',
        "sec_glossary": 'Glosario (uno por línea)',
        "save": 'Guardar',
        "reload_cfg": 'Recargar',
        "saved": 'ajustes guardados',
        "chain_order": 'orden, separado por comas',
        "get_key": "obtener clave \u2197",
        "tabs_hint2": "(doble clic renombra, clic derecho quita)",
        "rename_tab": "Renombrar pestaña",
        "autosave_hint": "los cambios se guardan solos",
        "test": "probar",
        "testing": "probando\u2026",
        "not_configured": "sin configurar",
        "anchor_lost": "panel de chat no visible ({score:.2f}) \u2014 en pausa",
        "anchor_lost_long": "sigue sin encontrarse el panel. Si nada lo tapa, vuelve a seleccionar las áreas.",
        "anchor_back": "panel de chat encontrado",
        "ocr_lang_hint": "paquetes instalados; añade más con tu gestor",
        "step_chat": "el área de texto del chat (sin la barra de pestañas)",
        "step_tabbar": "la barra de pestañas (incluye sus bordes)",
        "pick_title": "Selecciona el chat y la barra de pestañas",
        "pick_step": "[{n}/2] arrastra un recuadro sobre {what}",
    },
    "de": {
        "auto_translate": "Auto", "translate_now": "Jetzt übersetzen",
        "clear": "Leeren", "repick": "Bereiche neu wählen", "on_top": "Immer oben",
        "chat_to": "Chat nach:", "my_text_to": "Mein Text nach:", "ui_lang": "Oberfläche:",
        "starting": "Startet…", "detected": "erkannt: {lang}",
        "translate_tabs": "Reiter übersetzen:",
        "no_tabbar_yet": "Reiterleiste nicht kalibriert — „Bereiche neu wählen“",
        "my_message": "Meine Nachricht \u2192 {lang}",
        "translate_copy": "Übersetzen & kopieren (Strg+Enter)",
        "translating": "übersetze…", "copied": "in die Zwischenablage kopiert",
        "capturing": "Bild wird geholt…", "repicked": "Neu gewählt",
        "repicked_score": "Neu gewählt: Korrelation {score:.3f} ({verdict})",
        "pick_cancelled": "Abgebrochen, nichts geändert",
        "langs_changed": "Sprache: {target} (ausgehend {outgoing})",
        "stable": "stabil", "usable": "brauchbar", "too_low": "zu niedrig, neu wählen",
        "cannot_capture": "kein Bild", "anchor_on": " / Reiter-Anker aktiv",
        "anchor_off": " / keine Vorlage",
        "window_reacquired": "Spielfenster neu gefunden",
        "capture_failed": "Bild fehlgeschlagen: {err}", "ocr_failed": "OCR fehlgeschlagen: {err}",
        "no_new_messages": "keine neuen Nachrichten ({tab})",
        "tabbar_not_found": "Reiterleiste nicht gefunden (score {score:.2f}). "
                            "Bitte Bereiche neu wählen.",
        "translate_failed": "[Übersetzung fehlgeschlagen: {err}]",
        "anchor_recovered": "Reiterleiste {dy:+d}px verschoben, neu verankert",
        "pick_detail_chat": 'Nur den Nachrichtentext. Reiterleiste oben und Eingabezeile unten weglassen — vorher die Chat-Taste (T) drücken, damit die Zeile sichtbar ist.',
        "pick_detail_tabbar": 'Den ganzen Streifen samt oberem und unterem Rand. Der untere Rand verrät, welcher Reiter aktiv ist.',
        "pick_footer": 'Mit der linken Maustaste ziehen  ·  Esc bricht ab  ·  ein Klick ohne Ziehen wird ignoriert',
        "pick_of": 'Schritt {n} von 2',
        "tab_chat": 'Chat',
        "tab_compose": 'Verfassen',
        "engine": 'Dienst: {name}',
        "engine_none": 'Dienst: —',
        "engine_cooldown": 'Google gedrosselt, {secs}s',
        "tabs_overflow": "Reiterleiste voll — Namen hinter dem Rand unlesbar",
        "tabs_hint": "(Rechtsklick entfernt)",
        "tab_removed": "{name} aus der Liste entfernt",
        "tab_settings": 'Einstellungen',
        "sec_backends": 'Übersetzungsdienste',
        "sec_behaviour": 'Verhalten',
        "sec_ocr": 'OCR',
        "sec_glossary": 'Glossar (eins pro Zeile)',
        "save": 'Speichern',
        "reload_cfg": 'Neu laden',
        "saved": 'Einstellungen gespeichert',
        "chain_order": 'Reihenfolge, kommagetrennt',
        "get_key": "Schlüssel holen \u2197",
        "tabs_hint2": "(Doppelklick benennt um, Rechtsklick entfernt)",
        "rename_tab": "Reiter umbenennen",
        "autosave_hint": "Änderungen speichern sich selbst",
        "test": "testen",
        "testing": "teste\u2026",
        "not_configured": "nicht eingerichtet",
        "anchor_lost": "Chat-Panel nicht sichtbar ({score:.2f}) \u2014 pausiert",
        "anchor_lost_long": "Chat-Panel weiterhin nicht gefunden. Wenn nichts davorliegt, Bereiche neu wählen.",
        "anchor_back": "Chat-Panel wiedergefunden",
        "ocr_lang_hint": "installierte Pakete; weitere über die Paketverwaltung",
        "step_chat": "den Chat-Textbereich (ohne Reiterleiste)",
        "step_tabbar": "die Reiterleiste (mit oberem und unterem Rand)",
        "pick_title": "Chatbereich und Reiterleiste wählen",
        "pick_step": "[{n}/2] Rahmen um {what} ziehen",
    },
}

_UI_LANG = "en"

# ----------------------------------------------------------------------
# THEME
# ----------------------------------------------------------------------
# Hard-coded foregrounds assume a light window. Derive them from the actual
# background instead, so a dark desktop theme does not leave grey-on-grey.
LIGHT_PALETTE = {
    "bg": "#ffffff", "fg": "#111111", "dim": "#666666", "detail": "#444444",
    "src": "#5a5a5a", "dst": "#0a7d2b", "err": "#b00000", "accent": "#0b5fa5",
    "warn": "#9a5b00", "panel": "#d9d9d9",
}
DARK_PALETTE = {
    "bg": "#1e1e1e", "fg": "#e8e8e8", "dim": "#9aa0a6", "detail": "#c0c0c0",
    "src": "#9aa0a6", "dst": "#6ddf8f", "err": "#ff7b72", "accent": "#79b8ff",
    "warn": "#e3a008", "panel": "#303030",
}
PALETTE = dict(LIGHT_PALETTE)


def style_text(widget) -> None:
    """tk text widgets keep Tk's own light default; follow the palette."""
    try:
        widget.configure(
            background=PALETTE["bg"], foreground=PALETTE["fg"],
            insertbackground=PALETTE["fg"],
        )
    except Exception:
        pass


def init_palette(widget) -> dict:
    """Pick a palette from the luminance of the theme's own background."""
    global PALETTE
    from tkinter import ttk as _ttk

    bg = ""
    try:
        bg = _ttk.Style(widget).lookup("TFrame", "background") or ""
    except Exception:
        pass
    if not bg:
        try:
            bg = widget.cget("background")
        except Exception:
            bg = ""
    lum = 1.0
    if bg:
        try:
            r, g, b = (v / 65535 for v in widget.winfo_rgb(bg))
            lum = 0.299 * r + 0.587 * g + 0.114 * b
        except Exception:
            lum = 1.0
    # The theme background only decides light vs dark; the palette keeps its
    # own text background, so a text area stays white rather than taking the
    # frame's grey.
    PALETTE = dict(DARK_PALETTE if lum < 0.5 else LIGHT_PALETTE)
    # "bg" is the text-area background; a canvas or frame has to match the
    # theme's own colour instead, or it shows up as a white patch next to
    # every ttk widget around it.
    PALETTE["panel"] = bg or PALETTE["bg"]
    return PALETTE


def set_ui_lang(code: str) -> None:
    global _UI_LANG
    _UI_LANG = code if code in STRINGS else "en"


def t(key: str, **kw) -> str:
    text = STRINGS.get(_UI_LANG, STRINGS["en"]).get(key) or STRINGS["en"].get(key, key)
    return text.format(**kw) if kw else text


def default_ui_lang() -> str:
    """Guess from the environment so a fresh clone opens in the user's language."""
    import os

    tag = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
           or os.environ.get("LANG") or "")
    tag = tag.split(".")[0].replace("_", "-")
    for code in STRINGS:
        if code.lower() == tag.lower():
            return code
    base = tag.split("-")[0].lower()
    if base == "zh":
        return "zh-TW"
    for code in STRINGS:
        if code.lower() == base:
            return code
    return "en"


# ======================================================================
# CONFIG
# ======================================================================
@dataclass
class Config:
    backend: str = "auto"              # auto | mss | x11window
    window_title: str = "Champions of Regnum"
    # Which window to use when more than one matches the title -- an unmapped
    # leftover can linger after a restart. Ids change every launch, so the
    # default picks by on-screen position instead.
    #   largest | leftmost | rightmost | topmost | bottommost | an index "0".."n"
    window_pick: str = "largest"
    window_id: str = ""                # exact XID, e.g. "0x1a00003" (this session only)
    # x11window: relative to the game window. mss: absolute screen coords.
    region: list[int] = field(default_factory=lambda: [20, 676, 458, 150])
    monitor: int = 1                   # mss backend only
    # Tab bar anchoring. tabbar is [x, y, w, h] as measured when the template
    # was captured; the template is re-matched at runtime so resizing the chat
    # panel (which shifts the bar vertically) does not break the coordinates.
    tabbar: list[int] = field(default_factory=list)
    tabs: list[dict] = field(default_factory=list)   # [{name, x0, x1} rel. to tabbar]
    # What the template is matched against. The tab bar itself is useless for
    # this once private conversations open: the bar re-lays-out and scrolls,
    # so "Warmaster" can arrive clipped to "ster" and the correlation drops to
    # ~0.3. The scroll-button gutter down the left of the text area does not
    # move with the tabs; a short slice of it scores 0.84-0.92 across layouts.
    anchor_rect: list[int] = field(default_factory=list)   # [x, y, w, h]
    # left offset, width, height. Bigger than strictly needed: the gutter is
    # translucent, so a small patch is mostly moving scenery and correlates
    # poorly; 40x60 keeps enough opaque button structure to dominate.
    anchor_gutter: list[int] = field(default_factory=lambda: [20, 40, 60])
    tabs_disabled: list[str] = field(default_factory=list)
    # The panel is anchored at its bottom edge: resizing the chat window
    # moves the tab bar but leaves the bottom where it is. So the stored
    # region's bottom is treated as fixed and its height is recomputed from
    # wherever the tab bar turned up, which makes a resize self-correcting.
    follow_resize: bool = True
    anchor_search: int = 250           # +/- rows to search for the tab bar
    anchor_min_score: float = 0.60
    skip_when_unanchored: bool = True  # covered by another window = read nothing
    anchor_refresh_above: float = 0.95  # re-cut the anchor when it scores below this
    require_plausible_text: bool = True  # drop a frame with no sentence-like line
    active_tab_margin: float = 4.0
    tab_bottom_search: int = 6         # rows to hunt for the tab's bottom border
    keep_brackets: bool = True         # leave [item names] untranslated
    keep_speaker: bool = True          # leave the "Name:" prefix untranslated
    keep_latin_outgoing: bool = True   # keep ASCII jargon when you type CJK
    # Names the translator otherwise mangles. All three realms belong here:
    # "Syrtis" and "Alsius" happen to survive but "Ignis" comes back as a
    # Chinese transliteration and lowercase "ignis" as "fire god". Matched
    # whole-word and case-insensitively. Add your own; a term that never shows
    # up simply costs nothing.
    # The realm tab (Alsius / Syrtis / Ignis) re-shows other channels tagged
    # like "* Commerce * Seravi: ...". The tag word follows the game client's
    # language -- Comercio, Handel -- so this matches the shape, not any
    # particular word. OCR sometimes prepends a stray character, hence the
    # tolerance at the front.
    channel_marker: str = r"^[^A-Za-z0-9\[]{0,4}\*+\s*(?P<ch>[^*]{1,24}?)\s*\*+[\s:]*"
    # What to do when a line comes back exactly as it went in (already in the
    # target language, or nothing but a protected item link):
    #   collapse = print it once, hide = drop it, show = print both lines
    identical_lines: str = "collapse"
    glossary: list[str] = field(default_factory=lambda: [
        # realms
        "Alsius", "Syrtis", "Ignis",
        # castles and forts
        "Imperia", "Shaanarid", "Eferias", "Trelleborg", "Herbred",
        "Algaros", "Menirah", "Samal", "Stonehenge", "Montsognir",
        # common shorthand
        "WM", "TK", "RP", "magnas",
    ])
    retry_untranslated: bool = True    # re-send lines a batch left unchanged
    retry_limit: int = 5               # at most this many retries per batch
    gtx_cooldown: float = 120.0        # seconds to back off after a 429
    fallback_source: str = "en"        # assumed source when nothing can be detected
    # MyMemory is free and keyless but metered per IP: 5000 chars/day
    # anonymous, 50000 with a valid address in the "de" parameter. Chat lines
    # run ~60 chars, so anonymous is roughly 80 lines a day -- enough to cover
    # a Google outage, not enough to run on.
    mymemory_email: str = ""
    # Backends are tried in this order; one that is unconfigured or backing
    # off is skipped. google_free needs nothing but has no contract behind it;
    # deepl and google_cloud are documented and keyed; libretranslate is for a
    # self-hosted instance.
    providers: list[str] = field(
        default_factory=lambda: ["google_free", "mymemory"]
    )
    deepl_key: str = ""                # free-tier keys end in ":fx"
    google_cloud_key: str = ""
    libretranslate_url: str = ""       # e.g. http://localhost:5000
    libretranslate_key: str = ""
    ocr_lang: str = "eng"              # e.g. "spa+eng" once the pack is installed
    tesseract_cmd: str = ""            # leave empty to use PATH
    source_lang: str = "auto"         # pin to "es" if auto-detect guesses wrong
    # Per-tab override, e.g. {"Commerce": "es"}. Trade lines are short and
    # slangy, which is exactly where auto-detect slips; a tab that is almost
    # all one language does better pinned. Stray other-language lines are
    # still rescued by retry_untranslated.
    tab_source_lang: dict = field(default_factory=dict)
    target_lang: str = "zh-TW"
    outgoing_lang: str = "es"          # language your own messages get translated to
    interval: float = 1.5              # seconds between polls while chat is moving
    idle_interval: float = 6.0         # backs off to this while nothing changes
    autostart: bool = True             # start in auto mode (False = manual only)
    upscale: int = 3
    threshold: int = 110
    min_line_len: int = 3
    wrap_full_ratio: float = 0.97      # vs the widest row in the same frame
    input_line_sat: float = 0.50       # saturation above which the last row is your own typing
    font_size: int = 11
    ui_lang: str = ""                  # "" = guess from the system locale

    @classmethod
    def load(cls) -> "Config":
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
            cfg = cls(**known)
            # Write back when the file is out of step: new fields so they
            # are visible and editable rather than silently defaulting, and
            # fields that no longer exist so a removed option does not linger.
            if set(cls.__dataclass_fields__) ^ set(data):
                cfg.save()
            return cfg
        cfg = cls()
        cfg.save()
        return cfg

    def save(self) -> None:
        CONFIG_PATH.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def save_fields(self, *names: str) -> None:
        """Write only these fields, merging into whatever is on disk.

        The GUI and `--pick-region` are separate processes sharing one file.
        A blanket save from a GUI that loaded before the picker ran would put
        its stale (empty) tabbar back and silently undo the calibration.
        """
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            data = asdict(self)
        for name in names:
            data[name] = getattr(self, name)
        CONFIG_PATH.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )


# ======================================================================
# CAPTURE BACKENDS
# ======================================================================
class CaptureError(RuntimeError):
    pass


class MSSBackend:
    """Screen-region capture.

    Regions are relative to the chosen monitor, matching what grab_full()
    returns, so coordinates picked off a grab_full() image stay valid on a
    secondary monitor. Both backends share that convention.
    """

    name = "mss"

    def __init__(self, cfg: Config):
        import mss  # imported lazily so the x11 path works without it

        factory = getattr(mss, "MSS", None) or mss.mss
        self._sct = factory()
        self._monitors = self._sct.monitors
        self.cfg = cfg
        mon = self._monitors[min(cfg.monitor, len(self._monitors) - 1)]
        self._origin = (mon["left"], mon["top"])

    def grab(self, region: list[int] | None = None) -> Image.Image:
        x, y, w, h = region or self.cfg.region
        ox, oy = self._origin
        box = {"left": ox + x, "top": oy + y, "width": w, "height": h}
        shot = self._sct.grab(box)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def grab_full(self) -> Image.Image:
        mon = self._monitors[min(self.cfg.monitor, len(self._monitors) - 1)]
        shot = self._sct.grab(mon)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def describe(self) -> str:
        return (f"mss / monitor {self.cfg.monitor} @{self._origin} / "
                f"{len(self._monitors) - 1} screen(s)")

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            pass


class X11WindowBackend:
    """XGetImage on the game window. Region is relative to the window."""

    name = "x11window"

    def __init__(self, cfg: Config):
        from Xlib import X, display

        self._X = X
        self._display = display.Display()
        self.cfg = cfg
        self._win = self._find_window()
        if self._win is None:
            raise CaptureError(f"no X window titled {cfg.window_title!r} — is the game running?")

    def _find_window(self):
        return self._choose(self._candidates())

    def _candidates(self):
        root = self._display.screen().root
        candidates: list = []

        def walk(win):
            try:
                name = win.get_wm_name()
                cls = win.get_wm_class()
                geom = win.get_geometry()
            except Exception:
                return
            # Skip the mutter-provided decoration frame; we want the client window.
            is_frame = bool(cls) and "mutter" in " ".join(cls).lower()
            if name and self.cfg.window_title.lower() in str(name).lower() and not is_frame:
                # An unmapped leftover window still answers query_tree but makes
                # XGetImage raise BadMatch, so check it is actually on screen.
                try:
                    viewable = win.get_attributes().map_state == self._X.IsViewable
                except Exception:
                    viewable = False
                if viewable:
                    candidates.append(win)
            try:
                children = win.query_tree().children
            except Exception:
                return
            for child in children:
                walk(child)

        walk(root)
        return candidates

    def describe_candidates(self) -> list[dict]:
        """Every matching window, in the order the picker indexes them."""
        out = []
        for win in self._candidates():
            g = win.get_geometry()
            x, y = self._abs_pos(win)
            out.append({"id": hex(win.id), "x": x, "y": y,
                        "w": g.width, "h": g.height})
        return out

    def _abs_pos(self, win) -> tuple[int, int]:
        try:
            geom = win.get_geometry()
            t = win.translate_coords(self._display.screen().root, 0, 0)
            return -t.x, -t.y
        except Exception:
            return geom.x, geom.y

    def _choose(self, candidates):
        """Deterministic pick.

        The old code took max() by area, which ties whenever two windows are
        the same size and then returns whichever the tree walk reached first --
        not stable between runs. Sort first, then apply the rule.
        """
        if not candidates:
            return None
        wanted = (self.cfg.window_id or "").strip().lower()
        if wanted:
            for win in candidates:
                if hex(win.id) == wanted or str(win.id) == wanted:
                    return win
        ordered = sorted(candidates, key=lambda w: (self._abs_pos(w), w.id))
        rule = (self.cfg.window_pick or "largest").strip().lower()
        if rule.isdigit():
            return ordered[min(int(rule), len(ordered) - 1)]
        if rule == "leftmost":
            return ordered[0]
        if rule == "rightmost":
            return ordered[-1]
        if rule in ("topmost", "bottommost"):
            by_y = sorted(ordered, key=lambda w: (self._abs_pos(w)[1], w.id))
            return by_y[0] if rule == "topmost" else by_y[-1]
        area = lambda w: w.get_geometry().width * w.get_geometry().height
        return max(ordered, key=lambda w: (area(w), -w.id))

    def refresh_window(self) -> bool:
        """Re-resolve the window id, e.g. after the game was restarted."""
        win = self._find_window()
        if win is None:
            return False
        self._win = win
        return True

    def grab(self, region: list[int] | None = None) -> Image.Image:
        x, y, w, h = region or self.cfg.region
        geom = self._win.get_geometry()
        # Clamp so XGetImage never reads outside the drawable (it raises BadMatch).
        w = max(1, min(w, geom.width - x))
        h = max(1, min(h, geom.height - y))
        raw = self._win.get_image(x, y, w, h, self._X.ZPixmap, 0xFFFFFFFF)
        return Image.frombytes("RGB", (w, h), bytes(raw.data), "raw", "BGRX")

    def grab_full(self) -> Image.Image:
        geom = self._win.get_geometry()
        return self.grab([0, 0, geom.width, geom.height])

    def describe(self) -> str:
        geom = self._win.get_geometry()
        return f"x11window / {hex(self._win.id)} / {geom.width}x{geom.height}"

    def close(self) -> None:
        try:
            self._display.close()
        except Exception:
            pass


def is_blank(img: Image.Image) -> bool:
    """A capture that is a single flat colour means the compositor blocked us."""
    sample = img.convert("RGB").resize((32, 18))
    colors = sample.getcolors(maxcolors=32 * 18)
    return colors is not None and len(colors) <= 1


def make_backend(cfg: Config, verbose: bool = False):
    order = [cfg.backend] if cfg.backend != "auto" else ["mss", "x11window"]
    errors: list[str] = []
    for name in order:
        try:
            backend = MSSBackend(cfg) if name == "mss" else X11WindowBackend(cfg)
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {exc}")
            continue
        if cfg.backend == "auto":
            try:
                if is_blank(backend.grab_full()):
                    errors.append(f"{name}: capture is blank (compositor blocks screen reads)")
                    backend.close()
                    continue
            except Exception as exc:
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
                backend.close()
                continue
        if verbose:
            print(f"[capture] using {backend.describe()}")
            for err in errors:
                print(f"[capture] skipped {err}")
        return backend
    raise CaptureError("no usable capture backend:\n  " + "\n  ".join(errors))


# ======================================================================
# OCR
# ======================================================================
class Ocr:
    def __init__(self, cfg: Config):
        import pytesseract

        self._pt = pytesseract
        if cfg.tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = cfg.tesseract_cmd
        self.cfg = cfg

    def preprocess(self, img: Image.Image) -> Image.Image:
        """Upscale, invert, binarize — light chat text on a dark translucent panel."""
        c = self.cfg
        gray = img.convert("L")
        if c.upscale > 1:
            gray = gray.resize(
                (gray.width * c.upscale, gray.height * c.upscale), Image.LANCZOS
            )
        gray = ImageEnhance.Contrast(gray).enhance(2.0)
        inverted = ImageOps.invert(gray)
        return inverted.point(lambda p: 0 if p < c.threshold else 255)

    SPEAKER_RE = __import__("re").compile(r"^[^:]{1,40}:[ \t]+")
    MARKER_RE = __import__("re").compile(r"^[^A-Za-z0-9\[]{0,4}\*+")

    @staticmethod
    def trim_partial_rows(pre: Image.Image) -> tuple[Image.Image, int]:
        """Drop a text row that the crop cut through.

        The region's edge rarely lands between two lines, so a sliver of the
        row beyond it comes along. OCR invents something different from it on
        every pass -- the translucent panel keeps the background moving --
        which defeats the duplicate filter and floods the log with lines like
        "+ WUGRE ES PT euUt tse CHI!".

        Testing whether ink touches row 0 is not enough: a few blank pixels
        often sit above the clipped glyphs. Compare band heights instead, a
        clipped row being markedly shorter than a whole one.
        """
        w, h = pre.size
        px = pre.load()
        ink = [any(px[x, y] == 0 for x in range(0, w, 2)) for y in range(h)]
        bands, start = [], None
        for y in range(h + 1):
            lit = y < h and ink[y]
            if lit and start is None:
                start = y
            elif not lit and start is not None:
                bands.append((start, y))
                start = None
        if len(bands) < 3:
            return pre, 0
        heights = sorted(b1 - b0 for b0, b1 in bands)
        median = heights[len(heights) // 2]
        cutoff = median * 0.7
        top, bottom = 0, h
        if (bands[0][1] - bands[0][0]) < cutoff:
            top = bands[0][1]
        if (bands[-1][1] - bands[-1][0]) < cutoff:
            bottom = bands[-1][0]
        if top == 0 and bottom == h:
            return pre, 0
        if bottom - top < median * 2:
            return pre, 0
        return pre.crop((0, top, w, bottom)), top

    def has_speaker_colour(self, colour: Image.Image, y0: int, y1: int) -> bool:
        """Whether a row carries the near-white of a speaker's name.

        Regnum draws the name at 255 and the message body at 187. A wrapped
        continuation therefore has no white at all, which identifies it
        without reference to the panel's width -- the width test alone breaks
        as soon as the chat window is resized narrower than the calibrated
        region.
        """
        w, hh = colour.size
        y0, y1 = max(0, y0), min(hh, y1)
        px = colour.load()
        for y in range(y0, y1):
            for x in range(0, min(w, 220)):
                r, g, b = px[x, y][:3]
                if min(r, g, b) >= 235 and max(r, g, b) - min(r, g, b) <= 12:
                    return True
        return False

    def row_saturation(self, colour: Image.Image, y0: int, y1: int) -> float:
        """Saturation of a row's brightest text pixels."""
        import colorsys

        w, hh = colour.size
        y0, y1 = max(0, y0), min(hh, y1)
        px = colour.load()
        best = []
        for y in range(y0, y1):
            for x in range(0, w, 2):
                r, g, b = px[x, y][:3]
                if max(r, g, b) > 120:
                    best.append((max(r, g, b), (r, g, b)))
        if not best:
            return 0.0
        best.sort(reverse=True)
        top = [c for _, c in best[: max(8, len(best) // 6)]]
        avg = [sum(c[i] for c in top) / len(top) / 255 for i in range(3)]
        return colorsys.rgb_to_hsv(*avg)[1]

    def read_preprocessed(self, pre: Image.Image,
                          colour: Image.Image | None = None,
                          offset: int = 0) -> list[str]:
        """OCR the block and rejoin messages the game wrapped onto two rows.

        Two independent signals, both required: the row carries no white
        speaker name, and the row above it ran the full width. Fullness is
        measured against the widest row in the same frame rather than the
        calibrated region, so changing the chat window's width does not throw
        it off.
        """
        data = self._pt.image_to_data(
            pre, lang=self.cfg.ocr_lang, config="--psm 6",
            output_type=self._pt.Output.DICT,
        )
        rows: dict[tuple, dict] = {}
        for i, word in enumerate(data["text"]):
            if not word.strip():
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            left, right = data["left"][i], data["left"][i] + data["width"][i]
            top, bottom = data["top"][i], data["top"][i] + data["height"][i]
            row = rows.setdefault(
                key, {"words": [], "right": right, "top": top, "bottom": bottom}
            )
            row["words"].append(word)
            row["right"] = max(row["right"], right)
            row["top"] = min(row["top"], top)
            row["bottom"] = max(row["bottom"], bottom)

        if not rows:
            return []
        order = sorted(rows)
        # The in-game input line sits at the bottom of the panel and only
        # exists while you are typing, so it cannot be avoided when framing
        # the region. It is drawn in cyan -- saturation 0.86 against 0.00 for
        # ordinary chat -- which makes it easy to drop. Restricted to the last
        # row and to lines carrying no speaker or channel tag, so coloured
        # system messages survive.
        if colour is not None and len(order) > 1:
            last = rows[order[-1]]
            text = " ".join(last["words"]).strip()
            if not (self.SPEAKER_RE.match(text) or self.MARKER_RE.match(text)):
                scale = max(1, self.cfg.upscale)
                y0 = (last["top"] + offset) // scale
                y1 = (last["bottom"] + offset) // scale + 1
                if self.row_saturation(colour, y0, y1) >= self.cfg.input_line_sat:
                    order = order[:-1]
        widest = max(rows[k]["right"] for k in order) or 1
        scale = max(1, self.cfg.upscale)
        out: list[str] = []
        prev_full = False
        for key in order:
            row = rows[key]
            text = " ".join(row["words"]).strip()
            if not text:
                continue
            starts_message = bool(self.SPEAKER_RE.match(text)
                                  or self.MARKER_RE.match(text))
            if colour is not None and not starts_message:
                y0 = (row["top"] + offset) // scale
                y1 = (row["bottom"] + offset) // scale + 1
                starts_message = self.has_speaker_colour(colour, y0, y1)
            if out and prev_full and not starts_message:
                out[-1] = f"{out[-1]} {text}"
            else:
                out.append(text)
            prev_full = row["right"] / widest >= self.cfg.wrap_full_ratio
        return out

    def read(self, img: Image.Image) -> list[str]:
        pre, offset = self.trim_partial_rows(self.preprocess(img))
        return self.read_preprocessed(pre, img, offset)


# ======================================================================
# TAB BAR
# ======================================================================
TEMPLATE_PATH = CONFIG_PATH.with_name("tabbar_template.png")


def segment_tabs(strip: Image.Image, gap: int = 8, min_width: int = 12) -> list[tuple[int, int]]:
    """Split a tab-bar strip into label boxes by looking for text pixels.

    Labels render at luminance 200 (inactive) or 255 (active); the translucent
    panel behind them sits far below that, so a simple threshold separates them.
    """
    gray = strip.convert("L")
    w, h = gray.size
    px = gray.load()
    cols = [any(px[x, y] >= 190 for y in range(h)) for x in range(w)]

    runs: list[list[int]] = []
    start = None
    for x in range(w + 1):
        on = x < w and cols[x]
        if on and start is None:
            start = x
        elif not on and start is not None:
            if runs and start - runs[-1][1] <= gap:
                runs[-1][1] = x          # merge the gaps between letters
            else:
                runs.append([start, x])
            start = None
    return [(a, b) for a, b in runs if b - a >= min_width]


def row_profile(cell: Image.Image) -> list[float]:
    gray = cell.convert("L")
    w, h = gray.size
    px = gray.load()
    return [sum(px[x, y] for x in range(w)) / w for y in range(h)]


def border_strength(rows: list[float], inset: int = 0) -> float:
    """How strongly a tab draws the divider along its bottom edge.

    Inactive tabs are closed off by a bright line; the selected tab is open to
    the chat panel below it. Comparing two rows against the two above them is
    immune to the scene showing through the translucent panel -- which is what
    sank both mean brightness and text contrast as tests. (White label text
    marks a tab with unread messages, not the selected one.)

    `inset` counts rows up from the bottom of the crop, because a hand-drawn
    box rarely ends exactly on the border.
    """
    end = len(rows) - inset
    if end < 4:
        return 0.0
    return (rows[end - 1] + rows[end - 2]) / 2 - (rows[end - 3] + rows[end - 4]) / 2


class TabBar:
    """Locates the tab bar in a frame and reports which tab is selected."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.template = None
        if self.anchor and TEMPLATE_PATH.exists():
            import numpy as np

            tpl = np.asarray(Image.open(TEMPLATE_PATH).convert("L"), dtype=np.float32)
            tpl = self.edges(tpl)
            self.template = tpl - tpl.mean()
            self._norm = float(np.linalg.norm(self.template))

    @staticmethod
    def edges(arr):
        """Horizontal gradient magnitude.

        Matching raw pixels makes the template remember which tab was selected
        when it was cut: switch tabs and the selected one loses its underline
        while its label turns white, which dropped the correlation to 0.39 and
        tripped the "tab bar not found" warning even though the position was
        right. Gradients key on where the strokes and borders are rather than
        how bright they are, which took the same case back to 0.82.
        """
        import numpy as np

        return np.abs(np.diff(arr, axis=1, prepend=arr[:, :1]))

    @property
    def anchor(self) -> list[int]:
        """Rect the template is matched against; falls back to the tab bar."""
        return self.cfg.anchor_rect or self.cfg.tabbar

    @property
    def configured(self) -> bool:
        return self.template is not None

    def _score_at(self, garr, col: int, row: int, w: int, h: int) -> float:
        import numpy as np

        if row < 0 or col < 0 or row + h > garr.shape[0] or col + w > garr.shape[1]:
            return -1.0
        win = garr[row : row + h, col : col + w].copy()
        win -= win.mean()
        denom = float(np.linalg.norm(win)) * self._norm
        return float((win * self.template).sum() / denom) if denom > 0 else -1.0

    def locate(
        self, band: Image.Image, band_x: int, band_y: int, wide: bool = False
    ) -> tuple[int, int, float]:
        """Return (dx, dy, score): how far the bar moved from its stored spot.

        The vertical scan alone covers the common case, which is the chat panel
        being resized. If that scores poorly the panel probably moved sideways
        too, so fall back to a coarse 2-D sweep — too slow to run every frame,
        fine as a recovery path.
        """
        import numpy as np

        x, y, w, h = self.anchor
        # Gradient the whole band once, then slice windows out of it.
        arr = self.edges(np.asarray(band.convert("L"), dtype=np.float32))
        col0 = x - band_x
        rows = range(0, arr.shape[0] - h + 1)

        best = (0, 0, -1.0)
        for row in rows:
            score = self._score_at(arr, col0, row, w, h)
            if score > best[2]:
                best = (0, band_y + row - y, score)

        if best[2] >= self.cfg.anchor_min_score and not wide:
            return best

        for dx in range(-32, 33, 4):
            for row in range(0, arr.shape[0] - h + 1, 2):
                score = self._score_at(arr, col0 + dx, row, w, h)
                if score > best[2]:
                    best = (dx, band_y + row - y, score)
        return best

    def strip_of(self, band: Image.Image, band_x: int, band_y: int,
                 shift: int, dx: int = 0) -> Image.Image:
        x, y, w, h = self.cfg.tabbar
        top = y + shift - band_y
        left = x - band_x + dx
        return band.crop((left, top, left + w, top + h))

    def refresh_template(self, band: Image.Image, band_x: int, band_y: int) -> None:
        """Re-cut the anchor from the current frame.

        The gutter's buttons change appearance -- a scroll arrow greys out at
        the end of the list -- so a template cut once slowly stops matching:
        it decayed to 0.588 against a 0.60 threshold and every pass was being
        skipped while the chat underneath was perfectly readable. Re-cutting
        whenever the match is still trustworthy keeps it current.
        """
        import numpy as np

        x, y, w, h = self.anchor
        patch = band.crop((x - band_x, y - band_y, x - band_x + w, y - band_y + h))
        if patch.size != (w, h):
            return
        patch.convert("L").save(TEMPLATE_PATH)
        tpl = self.edges(np.asarray(patch.convert("L"), dtype=np.float32))
        self.template = tpl - tpl.mean()
        self._norm = float(np.linalg.norm(self.template))

    def active_index(self, strip: Image.Image, boxes: list[tuple[int, int]]) -> int | None:
        """Which of the live boxes is the selected tab."""
        if len(boxes) < 2:
            return 0 if boxes else None
        h = strip.height
        profiles = [row_profile(strip.crop((x0, 0, x1, h))) for x0, x1 in boxes]
        # Where the border falls inside the crop is unknown: framing the bar a
        # few pixels too tall leaves blank panel at the bottom and every tab
        # then scores ~0. Try a few insets and keep the clearest separation.
        best = (0.0, None)
        for inset in range(0, self.cfg.tab_bottom_search + 1):
            scored = sorted(
                (border_strength(rows, inset), i) for i, rows in enumerate(profiles)
            )
            margin = scored[1][0] - scored[0][0]
            if margin > best[0]:
                best = (margin, scored[0][1])
        margin, idx = best
        return idx if margin >= self.cfg.active_tab_margin else None


def read_tab_name(ocr, strip: Image.Image, x0: int, x1: int, cfg,
                  index: int = 0) -> str:
    """OCR one tab label. Only called when the tab layout changes.

    A tab whose name cannot be read -- clipped at the edge of the bar, or too
    narrow once many private conversations are open -- still gets a stable
    handle so it remains selectable in the filter row.
    """
    h = strip.height
    label = strip.crop((x0, 0, x1, h))
    big = ImageOps.invert(
        label.convert("L").resize(((x1 - x0) * 4, h * 4), Image.LANCZOS)
    ).point(lambda v: 0 if v < cfg.threshold else 255)
    try:
        name = ocr._pt.image_to_string(big, lang="eng", config="--psm 7").strip()
    except Exception:
        name = ""
    name = "".join(c for c in name if c.isalnum() or c in " -_'").strip()
    if len(normalize_tab(name)) < 2:
        return f"#{index + 1}"
    return name


def normalize_tab(name: str) -> str:
    """OCR jitters tab labels (Alsius -> 'A si s'), so compare loosely."""
    return "".join(c for c in name.lower() if c.isalnum())


def same_tab(a: str, b: str) -> bool:
    """Whether two tab labels name the same tab.

    Labels arrive mangled in two different ways: OCR jitter (Alsius ->
    "A si s") and the game clipping them when the bar scrolls (Warmaster ->
    "ster"). Clipping defeats a similarity score, so containment counts too.
    """
    x, y = normalize_tab(a), normalize_tab(b)
    if not x or not y:
        return False
    if x == y:
        return True
    if min(len(x), len(y)) >= 3 and (x in y or y in x):
        return True
    return SequenceMatcher(None, x, y).ratio() >= 0.8


def tab_is_muted(name: str, disabled: list[str]) -> bool:
    return any(same_tab(name, off) for off in disabled)


def is_fixed_channel(name: str, channels: list[dict]) -> bool:
    """True for the realm/commerce/clan style tabs recorded at calibration.

    Private conversations open and close and their labels get clipped, so they
    are never offered as filter checkboxes -- they simply always translate.
    """
    return any(same_tab(name, c.get("name", "")) for c in channels)


# ======================================================================
# TRANSLATION BACKENDS
# ======================================================================
class ProviderError(RuntimeError):
    """Raised so the chain can move on to the next backend."""


class Provider:
    """One translation service. Subclasses do the talking."""

    name = "?"
    needs_key = False

    def __init__(self, cfg: "Config"):
        self.cfg = cfg
        self.cooldown_until = 0.0

    def available(self) -> bool:
        return True

    def ready(self) -> bool:
        return self.available() and time.monotonic() >= self.cooldown_until

    def cooldown_left(self) -> int:
        return max(0, int(self.cooldown_until - time.monotonic()))

    def back_off(self, seconds: float) -> None:
        self.cooldown_until = time.monotonic() + seconds

    def translate(self, text: str, source: str, target: str) -> tuple[str, str | None]:
        """Return (translated text, detected source language or None)."""
        raise NotImplementedError

    @staticmethod
    def _post(url: str, data: bytes, headers: dict, timeout: int = 15) -> bytes:
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()

    @staticmethod
    def _get(url: str, headers: dict | None = None, timeout: int = 15) -> bytes:
        req = urllib.request.Request(url, headers=headers or {})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()


class GoogleFreeProvider(Provider):
    """The endpoint Google Translate's own web page uses. No key, no contract."""

    name = "Google"
    URL = "https://translate.googleapis.com/translate_a/single"

    def translate(self, text, source, target):
        query = urllib.parse.urlencode(
            {"client": "gtx", "sl": source or "auto", "tl": target, "dt": "t", "q": text}
        )
        try:
            raw = self._get(f"{self.URL}?{query}", {"User-Agent": "Mozilla/5.0"})
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self.back_off(self.cfg.gtx_cooldown)
            raise ProviderError(f"{self.name}: HTTP {exc.code}") from exc
        except Exception as exc:
            raise ProviderError(f"{self.name}: {short_err(exc)}") from exc
        data = json.loads(raw.decode("utf-8"))
        out = "".join(seg[0] for seg in data[0] if seg[0])
        detected = data[2] if len(data) > 2 and isinstance(data[2], str) else None
        return out, detected


class DeepLProvider(Provider):
    """DeepL API. The free tier's keys end in ":fx" and use a separate host."""

    name = "DeepL"
    needs_key = True
    # Target codes DeepL insists on qualifying.
    TARGETS = {"en": "EN-GB", "pt": "PT-PT", "zh-tw": "ZH-HANT", "zh-cn": "ZH-HANS",
               "zh": "ZH-HANS"}

    def available(self) -> bool:
        return bool(self.cfg.deepl_key.strip())

    def _endpoint(self) -> str:
        key = self.cfg.deepl_key.strip()
        host = "api-free" if key.endswith(":fx") else "api"
        return f"https://{host}.deepl.com/v2/translate"

    def translate(self, text, source, target):
        tl = self.TARGETS.get(target.lower(), target.split("-")[0].upper())
        fields = [("text", text), ("target_lang", tl)]
        if source and source != "auto":
            fields.append(("source_lang", source.split("-")[0].upper()))
        try:
            raw = self._post(
                self._endpoint(),
                urllib.parse.urlencode(fields).encode(),
                {"Authorization": f"DeepL-Auth-Key {self.cfg.deepl_key.strip()}",
                 "Content-Type": "application/x-www-form-urlencoded"},
            )
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 456):          # 456 = monthly quota exhausted
                self.back_off(self.cfg.gtx_cooldown)
            raise ProviderError(f"{self.name}: HTTP {exc.code}") from exc
        except Exception as exc:
            raise ProviderError(f"{self.name}: {short_err(exc)}") from exc
        data = json.loads(raw.decode("utf-8"))
        items = data.get("translations") or []
        if not items:
            raise ProviderError(f"{self.name}: empty response")
        return items[0].get("text", ""), (items[0].get("detected_source_language") or "").lower() or None


class GoogleCloudProvider(Provider):
    """Google Cloud Translation v2, billed, keyed, documented."""

    name = "Google Cloud"
    needs_key = True
    URL = "https://translation.googleapis.com/language/translate/v2"

    def available(self) -> bool:
        return bool(self.cfg.google_cloud_key.strip())

    def translate(self, text, source, target):
        fields = {"key": self.cfg.google_cloud_key.strip(), "q": text,
                  "target": target, "format": "text"}
        if source and source != "auto":
            fields["source"] = source
        try:
            raw = self._post(self.URL, urllib.parse.urlencode(fields).encode(),
                             {"Content-Type": "application/x-www-form-urlencoded"})
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self.back_off(self.cfg.gtx_cooldown)
            raise ProviderError(f"{self.name}: HTTP {exc.code}") from exc
        except Exception as exc:
            raise ProviderError(f"{self.name}: {short_err(exc)}") from exc
        items = json.loads(raw.decode("utf-8")).get("data", {}).get("translations") or []
        if not items:
            raise ProviderError(f"{self.name}: empty response")
        return items[0].get("translatedText", ""), \
            (items[0].get("detectedSourceLanguage") or "").lower() or None


class LibreTranslateProvider(Provider):
    """Self-hosted LibreTranslate. The public instance is behind Cloudflare."""

    name = "LibreTranslate"

    def available(self) -> bool:
        return bool(self.cfg.libretranslate_url.strip())

    def translate(self, text, source, target):
        body = {"q": text, "source": source or "auto",
                "target": target.split("-")[0], "format": "text"}
        if self.cfg.libretranslate_key.strip():
            body["api_key"] = self.cfg.libretranslate_key.strip()
        url = self.cfg.libretranslate_url.strip().rstrip("/") + "/translate"
        try:
            raw = self._post(url, json.dumps(body).encode(),
                             {"Content-Type": "application/json"})
        except Exception as exc:
            raise ProviderError(f"{self.name}: {short_err(exc)}") from exc
        data = json.loads(raw.decode("utf-8"))
        out = data.get("translatedText")
        if not out:
            raise ProviderError(f"{self.name}: empty response")
        detected = (data.get("detectedLanguage") or {}).get("language")
        return out, detected


class MyMemoryProvider(Provider):
    """Free and keyless but metered per IP: 5000 chars/day, 50000 with an email."""

    name = "MyMemory"

    def translate(self, text, source, target):
        from deep_translator import MyMemoryTranslator

        src = mymemory_code(source if source and source != "auto" else "")
        dst = mymemory_code(target)
        if not src or not dst:
            raise ProviderError(f"{self.name}: cannot map {source} -> {target}")
        if src == dst:
            return text, source
        kwargs = {"email": self.cfg.mymemory_email} if self.cfg.mymemory_email else {}
        try:
            out = MyMemoryTranslator(source=src, target=dst, **kwargs).translate(text) or ""
        except Exception as exc:
            raise ProviderError(f"{self.name}: {short_err(exc)}") from exc
        if "QUOTA" in out.upper() or "MYMEMORY WARNING" in out.upper():
            self.back_off(3600)
            raise ProviderError(f"{self.name}: daily quota reached")
        return out, None


PROVIDERS = {
    "google_free": GoogleFreeProvider,
    "deepl": DeepLProvider,
    "google_cloud": GoogleCloudProvider,
    "libretranslate": LibreTranslateProvider,
    "mymemory": MyMemoryProvider,
}


def mymemory_code(code: str) -> str | None:
    """Map a plain code onto MyMemory's region-qualified one."""
    if not code:
        return None
    from deep_translator.constants import MY_MEMORY_LANGUAGES_TO_CODES

    table = MY_MEMORY_LANGUAGES_TO_CODES
    if code in set(table.values()):
        return code
    base = code.split("-")[0].lower()
    matches = [(len(name.split()), name, c) for name, c in table.items()
               if c.split("-")[0].lower() == base]
    return min(matches)[2] if matches else None


# ======================================================================
# TRANSLATION
# ======================================================================
class Translator:
    """Runs a chain of backends, first ready one wins.

    A backend that is unconfigured, or backing off after a 429, is skipped
    rather than retried, so one dead service does not stall the rest.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._cache: dict[tuple[str, str, str], str] = {}
        self.last_detected: str | None = None
        self.last_provider: str | None = None
        self.last_error: str | None = None
        self._providers = [
            PROVIDERS[key](cfg) for key in cfg.providers if key in PROVIDERS
        ]

    @property
    def providers(self) -> list[Provider]:
        return self._providers

    def chain_status(self) -> list[tuple[str, str]]:
        """(name, state) for each configured backend, for the UI."""
        out = []
        for prov in self._providers:
            if not prov.available():
                state = "key" if prov.needs_key else "off"
            elif prov.cooldown_left():
                state = f"{prov.cooldown_left()}s"
            else:
                state = "ready"
            out.append((prov.name, state))
        return out

    def ready_provider(self) -> Provider | None:
        return next((p for p in self._providers if p.ready()), None)

    def cooldown_left(self) -> int:
        """Seconds until some backend is usable again; 0 when one is."""
        if self.ready_provider():
            return 0
        waits = [p.cooldown_left() for p in self._providers
                 if p.available() and p.cooldown_left()]
        return min(waits) if waits else 0

    def translate(self, text: str, target: str, source: str | None = None) -> str:
        source = source or self.cfg.source_lang
        key = (text, source, target)
        if key in self._cache:
            return self._cache[key]
        if source and target and source == target:
            return text

        errors = []
        for prov in self._providers:
            if not prov.ready():
                continue
            # Only the online services detect the source themselves; the rest
            # need one supplied, and a throttled first request means nothing
            # has been detected yet.
            src = source
            if src == "auto" and isinstance(prov, MyMemoryProvider):
                src = self.last_detected or guess_language(text, self.cfg.fallback_source)
            try:
                out, detected = prov.translate(text, src, target)
            except ProviderError as exc:
                errors.append(str(exc))
                continue
            except Exception as exc:
                errors.append(f"{prov.name}: {short_err(exc)}")
                continue
            if detected:
                self.last_detected = detected
            self.last_provider = prov.name
            self.last_error = None
            self._cache[key] = out
            return out

        self.last_error = "; ".join(errors) if errors else "no backend configured"
        raise ProviderError(self.last_error)

    _re = __import__("re")
    BRACKET = _re.compile(r"\[[^\]]*\]")
    # "Seravi: vendo set completo" -> speaker "Seravi". Names carry no colon
    # and always come first, so a short non-greedy prefix is enough.
    SPEAKER = _re.compile(r"^([^:]{1,40}):[ \t]+(.*)$")
    # Corner brackets never occur in game text and survive translation intact;
    # measured at 7/7 across a mixed es/de/en batch.
    PLACEHOLDER = "\u27e6{}\u27e7"

    def _protect(self, line: str, counter: list[int]) -> tuple[str, dict[str, str]]:
        """Swap the spans that must not be translated for placeholders.

        Two things have to survive verbatim: the speaker's name, because
        "Seravi" arriving as "賽拉維" makes it impossible to tell who is
        talking, and [item links], because a translated item name matches
        nothing on the in-game market.

        Placeholders rather than splitting the line apart: cutting the text
        into fragments strips the context the language detector needs, and
        short trade lines then get mis-detected (a German sentence came back
        untranslated, a line came back in Simplified rather than Traditional).
        Keeping one whole sentence per line fixed both.
        """
        mapping: dict[str, str] = {}

        def token(value: str) -> str:
            tok = self.PLACEHOLDER.format(counter[0])
            counter[0] += 1
            mapping[tok] = value
            return tok

        rest = line
        if self.cfg.keep_speaker:
            m = self.SPEAKER.match(rest)
            if m:
                rest = f"{token(m.group(1))}: {m.group(2)}"
        if self.cfg.keep_brackets:
            rest = self.BRACKET.sub(lambda m: token(m.group(0)), rest)
        glos = self._glossary_re()
        if glos is not None:
            rest = glos.sub(lambda m: token(m.group(0)), rest)
        return rest, mapping

    CJK = _re.compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")

    def _glossary_re(self):
        """Whole-word, case-insensitive pattern built from cfg.glossary."""
        terms = [x for x in self.cfg.glossary if x.strip()]
        if not terms:
            return None
        key = tuple(terms)
        if getattr(self, "_glos_key", None) != key:
            joined = "|".join(self._re.escape(x) for x in
                              sorted(terms, key=len, reverse=True))
            self._glos_key = key
            self._glos_re = self._re.compile(
                rf"(?<![A-Za-z0-9])(?:{joined})(?![A-Za-z0-9])", self._re.I
            )
        return self._glos_re
    LATIN_WORD = _re.compile(r"[A-Za-z][A-Za-z0-9'\u2019-]*")

    def translate_outgoing(self, text: str, target: str) -> str:
        """Translate something you typed, keeping game jargon as you wrote it.

        Typing Chinese with English terms mixed in is the normal case, and
        those terms are what the other players actually recognise: "fort" came
        back as "fuerte" (strong) and "staff" as "personal" (employee). When
        the text contains CJK, every Latin run is treated as jargon and passed
        through. Text with no CJK is sent as-is — there would be nothing left.
        """
        if not self.cfg.keep_latin_outgoing or not self.CJK.search(text):
            return self.translate(text, target, "auto")

        counter = [0]
        mapping: dict[str, str] = {}

        def swap(m):
            tok = self.PLACEHOLDER.format(counter[0])
            counter[0] += 1
            mapping[tok] = m.group(0)
            return tok

        glos = self._glossary_re()
        staged = glos.sub(swap, text) if glos is not None else text
        out = self.translate(self.LATIN_WORD.sub(swap, staged), target, "auto")
        for tok, value in mapping.items():
            out = out.replace(tok, value)
        return out

    def translate_chat_lines(
        self, lines: list[str], target: str, source: str | None = None
    ) -> list[str]:
        counter = [0]
        protected, maps = [], []
        for line in lines:
            text, mapping = self._protect(line, counter)
            protected.append(text)
            maps.append(mapping)

        translated = self.translate_lines(protected, target, source)

        # A batch gets one detected source language. When that guess matches
        # the target (a German player reading mostly-Spanish chat, say) Google
        # hands the text straight back, and minority-language lines come back
        # untouched either way. Re-send just those, one at a time, so they get
        # their own detection. Costs nothing on a batch that translated fine.
        if self.cfg.retry_untranslated:
            retried = 0
            for i, (before, after) in enumerate(zip(protected, translated)):
                if retried >= self.cfg.retry_limit:
                    break
                if after.strip() != before.strip():
                    continue
                if len(self._re.findall(r"[A-Za-z]{3,}", before)) < 3:
                    continue          # too short to be worth a request
                try:
                    again = self.translate(before, target, "auto")
                except Exception:
                    continue
                if again.strip() and again.strip() != before.strip():
                    translated[i] = again
                    retried += 1

        out = []
        for original, text, mapping in zip(lines, translated, maps):
            speaker = None
            for tok, value in mapping.items():
                if tok in text:
                    text = text.replace(tok, value)
                elif speaker is None and mapping and tok == next(iter(mapping)):
                    speaker = value          # placeholder was dropped in transit
            if speaker is not None:
                text = f"{speaker}: {text}"
            out.append(text.strip() or original)
        return out

    def translate_lines(
        self, lines: list[str], target: str, source: str | None = None
    ) -> list[str]:
        """One request for the whole batch; fall back to per-line on mismatch."""
        if not lines:
            return []
        try:
            out = self.translate("\n".join(lines), target, source)
            parts = [p.strip() for p in out.split("\n")]
            if len(parts) == len(lines):
                return parts
        except Exception:
            pass
        results = []
        for line in lines:
            try:
                results.append(self.translate(line, target, source))
            except Exception as exc:
                results.append(t("translate_failed", err=short_err(f"{type(exc).__name__}: {exc}")))
        return results


# ======================================================================
# LINE DEDUPE
# ======================================================================
_PUNCT = str.maketrans("：，。！？；（）", ":,.!?;()")


# Enough of each language's function words to tell Regnum's chat apart. Used
# only when the Google endpoint is throttled and MyMemory needs a concrete
# source language -- it has no auto-detect of its own.
STOPWORDS = {
    "es": "de que la el no en para por con hay vamos esta los las un una se me "
          "te lo al si mas como pero ya todo bien nada donde quien cuanto vendo "
          "compro busco",
    "en": "the is to in and you this that for with have are was not but all can "
          "get just like what when who how there here hunter knight game",
    "de": "der die das und ist nicht ich zu den mit auf ein eine von im für aber "
          "auch noch wie was wer wo wenn haben sein werden",
    "pt": "que nao para com uma dos mais esta você isso aqui onde quem quando "
          "vendo compro procuro muito bem tudo",
    "fr": "le la les des que pour avec dans est pas une sur plus vous nous mais "
          "tout bien ou qui quoi",
    "it": "che non per con una gli sono come più dove quando vendo compro molto "
          "bene tutto",
}


def looks_like_text(lines: list[str], min_words: int = 3) -> bool:
    """Whether a frame plausibly contains chat at all.

    A window dragged over the chat area leaves the anchor alone when it only
    covers the text, so the position still matches and OCR happily returns
    things like "7 ch" / "Wee". Requiring one line that reads as a sentence
    filters that without discarding real system lines such as
    "Viata is online".
    """
    for line in lines:
        words = [w for w in line.split() if sum(c.isalpha() for c in w) >= 2]
        if len(words) >= min_words:
            return True
    return False


def ocr_lang_choices() -> list[str]:
    """Language packs tesseract actually has, plus the useful combinations.

    Typing a code that is not installed fails at OCR time with nothing on
    screen to explain it, so offer what is really there.
    """
    try:
        import pytesseract

        langs = [l for l in pytesseract.get_languages(config="") if l != "osd"]
    except Exception:
        return ["eng"]
    langs.sort()
    out = list(langs)
    for other in langs:
        if other != "eng" and "eng" in langs:
            out.append(f"{other}+eng")
    return out


def guess_language(text: str, default: str = "en") -> str:
    """Rough source-language guess from function words."""
    words = {w.strip(".,!?:;()[]'\"").lower() for w in text.split()}
    if not words:
        return default
    best, best_hits = default, 0
    for code, markers in STOPWORDS.items():
        hits = len(words & set(markers.split()))
        if hits > best_hits:
            best, best_hits = code, hits
    return best if best_hits else default


def short_err(exc: object, limit: int = 110) -> str:
    """First line of an exception, clipped.

    deep_translator raises LanguageNotSupportedException with its entire
    supported-language dictionary inlined -- roughly 10 KB, which lands in the
    transcript once per failed line and buries everything else.
    """
    text = " ".join(str(exc).split())
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def same_text(a: str, b: str) -> bool:
    """True when a translation says nothing the source did not already say.

    Google answers in full-width punctuation, so a line it passed through
    unchanged still differs byte for byte from the original.
    """
    def key(x: str) -> str:
        return "".join(x.translate(_PUNCT).split())

    return key(a) == key(b)


def split_channel(line: str, pattern) -> tuple[str | None, str]:
    """Pull a "* Commerce *" style tag off the front of a line.

    Returns (channel, remainder). The realm tab repeats other channels with
    this tag attached, so one message reaches us as two different strings;
    stripping the tag makes the copies compare equal.
    """
    if pattern is None:
        return None, line
    m = pattern.match(line)
    if not m:
        return None, line
    return m.group("ch").strip(), line[m.end():]


class LineTracker:
    """Chat scrolls, so every frame repeats most of the previous one.

    One tracker covers all tabs: the realm tab echoes Commerce, and per-tab
    state would translate and print those lines a second time.

    Repeats are rarely byte-identical because OCR jitters, so there are two
    passes. An exact set spans the whole history and costs nothing. Fuzzy
    matching is reserved for longer lines, over a short window, behind a
    character-set prefilter — SequenceMatcher runs about 37us a call, so
    comparing every new line against a full history would cost more than the
    OCR that produced it. Short lines skip fuzzy entirely: "D I Z Z A: 14"
    and "D I Z Z A: 15" score 0.857, close enough to the threshold that real
    messages would quietly disappear.
    """

    def __init__(self, min_len: int, history: int = 400, ratio: float = 0.88,
                 fuzzy_window: int = 80, fuzzy_min_len: int = 14,
                 channel_pattern=None):
        self.channel_pattern = channel_pattern
        self.min_len = min_len
        self.history = history
        self.ratio = ratio
        self.fuzzy_window = fuzzy_window
        self.fuzzy_min_len = fuzzy_min_len
        self._seen: list[tuple[str, frozenset]] = []
        self._exact: set[str] = set()

    def _norm(self, line: str) -> str:
        # Normalise past the channel tag so "* Commerce * Seravi: x" and the
        # bare "Seravi: x" from the Commerce tab collapse to one entry. Fuzzy
        # matching cannot carry this: the tag adds ~10 characters, enough to
        # push a short line under the similarity threshold.
        _, body = split_channel(line, self.channel_pattern)
        return "".join(ch for ch in body.lower() if ch.isalnum())

    def _is_repeat(self, norm: str) -> bool:
        if len(norm) < self.fuzzy_min_len:
            return False
        chars = frozenset(norm)
        length = len(norm)
        for prev, prev_chars in self._seen[-self.fuzzy_window :]:
            if abs(len(prev) - length) > length * 0.25:
                continue
            overlap = len(chars & prev_chars)
            if overlap / max(1, len(chars | prev_chars)) < 0.7:
                continue
            if SequenceMatcher(None, norm, prev).ratio() >= self.ratio:
                return True
        return False

    def new_lines(self, lines: list[str]) -> list[str]:
        fresh = []
        for line in lines:
            norm = self._norm(line)
            if len(norm) < self.min_len or norm in self._exact:
                continue
            if self._is_repeat(norm):
                continue
            self._seen.append((norm, frozenset(norm)))
            self._exact.add(norm)
            fresh.append(line)
        if len(self._seen) > self.history:
            self._seen = self._seen[-self.history :]
            self._exact = {norm for norm, _ in self._seen}
        return fresh


# ======================================================================
# WORKER
# ======================================================================
class Worker(threading.Thread):
    def __init__(self, cfg: Config, out_q: queue.Queue):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.out_q = out_q
        self.enabled = threading.Event()
        self.once = threading.Event()
        self.stopped = threading.Event()
        self.snapshot = threading.Event()   # UI asks for a frame to pick on
        self.reload = threading.Event()     # config changed; rebuild anchors
        self.backend = None
        self.translator: Translator | None = None
        self.tabbar: TabBar | None = None
        # One tracker for every tab, not one per tab: the realm tab repeats
        # what Commerce already showed, so per-tab state would translate and
        # print those lines twice.
        self._tracker: LineTracker | None = None
        self._channel_re = None
        self._tab_sig: tuple = ()
        self._warned_overflow = False
        self._anchor_misses = 0
        self._next_refresh = 0.0
        self._tab_names: list[str] = []
        self._warned_anchor = False

    def post(self, kind: str, payload) -> None:
        self.out_q.put((kind, payload))

    def _band_rect(self) -> tuple[int, int, int, int]:
        """One grab covering both the tab-bar search range and the chat area."""
        rx, ry, rw, rh = self.cfg.region
        if not self.cfg.tabbar:
            return rx, ry, rw, rh
        tx, ty, tw, th = self.cfg.tabbar
        ax, ay, aw, ah = self.cfg.anchor_rect or self.cfg.tabbar
        pad = self.cfg.anchor_search
        x = min(rx, tx, ax)
        y = max(0, min(ry, ty, ay) - pad)
        w = max(rx + rw, tx + tw, ax + aw) - x
        # The bottom is fixed, so the band only has to reach further up.
        h = (ry + rh + 8) - y
        return x, y, w, h

    def _read_tabs(self, ocr, band, bx, by, shift, dx) -> str | None:
        """Segment the tab bar live and name any tab that is new.

        The tab list cannot be frozen at calibration time: private
        conversations open as extra tabs on the right and close again.
        Segmenting costs about 1 ms, so it runs every pass; the OCR that
        names them only runs when the layout actually changes.
        """
        strip = self.tabbar.strip_of(band, bx, by, shift, dx)
        boxes = segment_tabs(strip)
        if not boxes:
            return None
        sig = tuple(boxes)
        if sig != self._tab_sig:
            self._tab_sig = sig
            self._tab_names = [
                read_tab_name(ocr, strip, x0, x1, self.cfg, i)
                for i, (x0, x1) in enumerate(boxes)
            ]
            # A box running into the right edge means the bar has more tabs
            # than it can show; names past that point are unreadable.
            if boxes[-1][1] >= strip.width - 2 and not self._warned_overflow:
                self._warned_overflow = True
                self.post("info", t("tabs_overflow"))
            self.post("tabs", list(self._tab_names))
        idx = self.tabbar.active_index(strip, boxes)
        if idx is None or idx >= len(self._tab_names):
            return None
        return self._tab_names[idx]

    def _recover_anchor(self) -> bool:
        """Find the tab bar anywhere in the window and re-centre on it.

        Moves the stored tab bar and the chat region by the same delta while
        pinning the region's bottom edge, so the geometry stays consistent and
        the next ordinary match lands back at shift 0.
        """
        try:
            full = self.backend.grab_full()
        except Exception:
            return False
        tx, ty, tw, th = self.tabbar.anchor
        strip = full.crop((tx, 0, tx + tw, full.height))
        _dx, found_y, score = self.tabbar.locate(strip, 0, 0)
        if score < self.cfg.anchor_min_score or found_y == ty:
            return False
        delta = found_y - ty
        rx, ry, rw, rh = self.cfg.region
        bx_, by_, bw_, bh_ = self.cfg.tabbar
        bottom = ry + rh
        new_top = min(max(0, ry + delta), bottom - 20)
        if self.cfg.anchor_rect:
            self.cfg.anchor_rect = [tx, found_y, tw, th]
        self.cfg.tabbar = [bx_, by_ + delta, bw_, bh_]
        self.cfg.region = [rx, new_top, rw, bottom - new_top]
        self.cfg.save_fields("anchor_rect", "tabbar", "region")
        self._tracker = None
        self._warned_anchor = False
        self.post("info", t("anchor_recovered", dy=delta))
        return True

    def run(self) -> None:
        try:
            # The Xlib display must live in the thread that uses it.
            self.backend = make_backend(self.cfg)
            ocr = Ocr(self.cfg)
            self.translator = Translator(self.cfg)
            self.tabbar = TabBar(self.cfg)
            self._channel_re = (
                re.compile(self.cfg.channel_marker) if self.cfg.channel_marker else None
            )
        except Exception as exc:
            self.post("fatal", f"{type(exc).__name__}: {exc}")
            return

        note = self.backend.describe()
        note += t("anchor_on") if self.tabbar.configured else t("anchor_off")
        self.post("status", note)

        bx, by, bw, bh = self._band_rect()
        last_digest = None
        idle = 0

        while not self.stopped.is_set():
            # The Xlib display belongs to this thread, so the UI cannot grab a
            # frame itself; it asks here and gets the image back on the queue.
            if self.snapshot.is_set():
                self.snapshot.clear()
                try:
                    self.post("snapshot", self.backend.grab_full())
                except Exception as exc:
                    self.post("error", t("capture_failed", err=short_err(exc)))

            if self.reload.is_set():
                self.reload.clear()
                self.tabbar = TabBar(self.cfg)
                self.translator = Translator(self.cfg)
                self._tracker = None
                self._warned_anchor = False
                bx, by, bw, bh = self._band_rect()
                last_digest = None
                self.post("status", self.backend.describe() + (
                    t("anchor_on") if self.tabbar.configured else t("anchor_off")))

            if not (self.enabled.is_set() or self.once.is_set()):
                time.sleep(0.1)
                continue
            forced = self.once.is_set()
            self.once.clear()

            try:
                band = self.backend.grab([bx, by, bw, bh])
            except Exception as exc:
                if hasattr(self.backend, "refresh_window") and self.backend.refresh_window():
                    self.post("info", t("window_reacquired"))
                else:
                    self.post("error", t("capture_failed", err=short_err(exc)))
                    time.sleep(2.0)
                continue

            # --- anchor on the tab bar ---------------------------------
            dx, shift, active = 0, 0, None
            if self.tabbar.configured:
                dx, shift, score = self.tabbar.locate(band, bx, by)
                if score < self.cfg.anchor_min_score:
                    # The band reaches only anchor_search rows above the stored
                    # bar, so a large resize can push it out of view entirely
                    # and the match collapses to noise. Sweep the whole window
                    # once and move the stored geometry to wherever it turned
                    # up -- telling the user to re-select would be busywork,
                    # nothing is actually miscalibrated.
                    if self._recover_anchor():
                        bx, by, bw, bh = self._band_rect()
                        last_digest = None
                        continue
                    # Being covered by an inventory window is the common
                    # case and fixes itself, so say that first; only a run of
                    # failures means the calibration is actually wrong.
                    self._anchor_misses += 1
                    if self._anchor_misses == 1:
                        self.post("info", t("anchor_lost", score=score))
                    elif self._anchor_misses == 20 and not self._warned_anchor:
                        self.post("error", t("anchor_lost_long"))
                        self._warned_anchor = True
                    if self.cfg.skip_when_unanchored:
                        # Dragging an inventory or character window over the
                        # chat hides the anchor. Reading anyway means OCR'ing
                        # whatever now sits at the stored coordinates, which
                        # is where lines like "ae EE eS NRE eI Sew Ne" came
                        # from. Not knowing where the chat is beats inventing
                        # its contents.
                        time.sleep(self.cfg.interval)
                        continue
                    dx = shift = 0
                else:
                    if self._anchor_misses:
                        self.post("info", t("anchor_back"))
                    self._anchor_misses = 0
                    self._warned_anchor = False
                    # Keep the anchor from drifting out of range: while the
                    # geometry is unchanged and the match is still good, take
                    # a fresh copy.
                    if (dx == 0 and shift == 0
                            and score < self.cfg.anchor_refresh_above
                            and time.monotonic() >= self._next_refresh):
                        self.tabbar.refresh_template(band, bx, by)
                        self._next_refresh = time.monotonic() + 30.0
                    active = self._read_tabs(ocr, band, bx, by, shift, dx)

            rx, ry, rw, rh = self.cfg.region
            if self.cfg.follow_resize:
                # Keep the bottom put and let the top ride the tab bar.
                height = max(20, (ry + rh) - (ry + shift))
            else:
                height = rh
            top = ry + shift - by
            left = rx - bx + dx
            top = max(0, min(top, band.height - 20))
            height = min(height, band.height - top)
            chat = band.crop((left, top, left + rw, top + height))

            # --- change detection on the binarized image ---------------
            # Hashing the raw crop is useless: the panel is translucent, so the
            # scene behind it changes every frame. After thresholding, only the
            # text survives, which is what we actually care about.
            pre, pre_offset = ocr.trim_partial_rows(ocr.preprocess(chat))
            digest = hashlib.blake2b(pre.tobytes(), digest_size=16).digest()
            if digest == last_digest and not forced:
                idle += 1
                time.sleep(self.cfg.idle_interval if idle > 3 else self.cfg.interval)
                continue
            last_digest = digest
            idle = 0

            try:
                lines = ocr.read_preprocessed(pre, chat, pre_offset)
            except Exception as exc:
                self.post("error", t("ocr_failed", err=short_err(exc)))
                time.sleep(2.0)
                continue

            if self._tracker is None:
                self._tracker = LineTracker(
                    self.cfg.min_line_len, channel_pattern=self._channel_re
                )
            if self.cfg.require_plausible_text and not looks_like_text(lines):
                # Something is covering the chat text even though the anchor
                # still matches; nothing here is worth translating.
                time.sleep(self.cfg.interval)
                continue
            fresh = self._tracker.new_lines(lines)
            if (active and is_fixed_channel(active, self.cfg.tabs)
                    and tab_is_muted(active, self.cfg.tabs_disabled)):
                time.sleep(self.cfg.interval)
                continue
            if self.cfg.tabs_disabled and self._channel_re is not None:
                # Unticking Commerce should also silence the copies the realm
                # tab carries, not only the Commerce tab itself.
                fresh = [
                    ln for ln in fresh
                    if not tab_is_muted(
                        split_channel(ln, self._channel_re)[0] or "",
                        self.cfg.tabs_disabled,
                    )
                ]

            if fresh:
                source = self.cfg.tab_source_lang.get(active or "") or None
                translated = self.translator.translate_chat_lines(
                    fresh, self.cfg.target_lang, source
                )
                self.post(
                    "lines",
                    (active, list(zip(fresh, translated)), self.translator.last_detected),
                )
            elif forced:
                self.post("info", t("no_new_messages", tab=active or "?"))

            time.sleep(self.cfg.interval)

        if self.backend:
            self.backend.close()

    def translate_outgoing(self, text: str, callback) -> None:
        def task():
            try:
                out = self.translator.translate_outgoing(text, self.cfg.outgoing_lang)
            except Exception as exc:
                out = t("translate_failed", err=short_err(exc))
            self.out_q.put(("outgoing", (out, callback)))

        threading.Thread(target=task, daemon=True).start()


# ======================================================================
# UI
# ======================================================================
class App:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.q: queue.Queue = queue.Queue()
        self._last_tab: str | None = None
        self.tab_vars: dict = {}
        # Live tab names from the worker. The calibrated list is only a seed:
        # private conversations open and close as extra tabs while you play.
        self.tab_names: list[str] = [t["name"] for t in cfg.tabs]
        self.provider_result: dict = {}
        self.worker = Worker(cfg, self.q)

        self.root = tk.Tk()
        init_palette(self.root)
        self.root.title("Regnum Chat Translator")
        self.root.geometry("560x720")
        self.root.minsize(460, 430)
        self.root.attributes("-topmost", True)

        self._build()
        self.worker.start()
        self.root.after(100, self._drain)

    def _build(self) -> None:
        cfg = self.cfg
        mono = ("TkFixedFont", cfg.font_size)
        values = [lang_label(c) for c, _ in LANGUAGES]

        # Only genuinely window-level controls live outside the tabs. Polling,
        # one-shot translate, clearing the log and re-calibrating the capture
        # area all act on the chat side, so they belong to that tab.
        bar = ttk.Frame(self.root, padding=(8, 6))
        bar.pack(fill="x")
        ttk.Checkbutton(
            bar, text=t("on_top"), variable=tk.BooleanVar(value=True),
            command=lambda: self.root.attributes(
                "-topmost", not self.root.attributes("-topmost")
            ),
        ).pack(side="left")
        self.ui_box = ttk.Combobox(
            bar, width=11, state="readonly",
            values=[name for _, name in UI_LANGUAGES],
        )
        self.ui_box.set(dict(UI_LANGUAGES).get(cfg.ui_lang, "English"))
        self.ui_box.pack(side="right")
        self.ui_box.bind("<<ComboboxSelected>>", self._change_ui_lang)
        ttk.Label(bar, text=t("ui_lang"), foreground=PALETTE["dim"]).pack(side="right", padx=(0, 4))

        status_row = ttk.Frame(self.root, padding=(8, 0))
        status_row.pack(side="bottom", fill="x", pady=(0, 6))
        self.status = ttk.Label(status_row, text=t("starting"), foreground=PALETTE["dim"])
        self.status.pack(side="left")
        self.engine = ttk.Label(status_row, text=t("engine_none"), foreground=PALETTE["dim"])
        self.engine.pack(side="right")

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=6, pady=(4, 0))

        # --- tab 1: the game's chat ----------------------------------------
        chat = ttk.Frame(nb, padding=6)
        nb.add(chat, text=t("tab_chat"))

        actions = ttk.Frame(chat)
        actions.pack(fill="x")
        self.auto_var = tk.BooleanVar(value=cfg.autostart)
        ttk.Checkbutton(
            actions, text=t("auto_translate"), variable=self.auto_var,
            command=self._toggle_auto,
        ).pack(side="left")
        ttk.Button(actions, text=t("translate_now"),
                   command=self.worker.once.set).pack(side="left", padx=6)
        ttk.Button(actions, text=t("clear"), command=self._clear).pack(side="left")
        ttk.Button(actions, text=t("repick"),
                   command=self._repick).pack(side="left", padx=6)

        in_row = ttk.Frame(chat, padding=(0, 6, 0, 0))
        in_row.pack(fill="x")
        ttk.Label(in_row, text=t("chat_to")).pack(side="left")
        self.target_box = ttk.Combobox(in_row, width=19, values=values)
        self.target_box.set(lang_label(cfg.target_lang))
        self.target_box.pack(side="left", padx=4)
        self.detected = ttk.Label(in_row, text="", foreground=PALETTE["dim"])
        self.detected.pack(side="right")

        self.filters = ttk.Frame(chat, padding=(0, 4))
        self.filters.pack(fill="x")
        self._build_tab_filters()

        self.output = scrolledtext.ScrolledText(
            chat, wrap="word", font=mono, height=10, state="disabled"
        )
        self.output.pack(fill="both", expand=True, pady=(4, 0))
        style_text(self.output)
        self.output.tag_config("src", foreground=PALETTE["src"])
        self.output.tag_config("dst", foreground=PALETTE["dst"])
        self.output.tag_config("meta", foreground=PALETTE["err"])
        self.output.tag_config("tab", foreground=PALETTE["accent"])

        # --- tab 2: what you want to say ------------------------------------
        compose = ttk.Frame(nb, padding=6)
        nb.add(compose, text=t("tab_compose"))

        out_row = ttk.Frame(compose)
        out_row.pack(fill="x")
        ttk.Label(out_row, text=t("my_text_to")).pack(side="left")
        self.outgoing_box = ttk.Combobox(out_row, width=19, values=values)
        self.outgoing_box.set(lang_label(cfg.outgoing_lang))
        self.outgoing_box.pack(side="left", padx=4)
        self.outgoing = ttk.Label(out_row, text="", foreground=PALETTE["dst"])
        self.outgoing.pack(side="left", padx=8)

        self.input = tk.Text(compose, height=4, wrap="word", font=mono)
        style_text(self.input)
        self.input.pack(fill="x", pady=(6, 0))
        self.input.bind("<Control-Return>", lambda _e: self._translate_outgoing())
        send_actions = ttk.Frame(compose)
        send_actions.pack(fill="x", pady=6)
        ttk.Button(send_actions, text=t("translate_copy"),
                   command=self._translate_outgoing).pack(side="left")
        ttk.Button(send_actions, text=t("clear"),
                   command=self._clear_sent).pack(side="left", padx=6)
        self.sent = scrolledtext.ScrolledText(
            compose, wrap="word", font=mono, height=6, state="disabled"
        )
        self.sent.pack(fill="both", expand=True)
        style_text(self.sent)
        self.sent.tag_config("src", foreground=PALETTE["src"])
        self.sent.tag_config("dst", foreground=PALETTE["dst"])

        self._build_settings(nb)

        for box in (self.target_box, self.outgoing_box):
            box.bind("<<ComboboxSelected>>", self._change_langs)
            box.bind("<Return>", self._change_langs)
            box.bind("<FocusOut>", self._change_langs)

        if self.auto_var.get():
            self.worker.enabled.set()
        else:
            self.worker.enabled.clear()

    def _clear_sent(self) -> None:
        self.sent.configure(state="normal")
        self.sent.delete("1.0", tk.END)
        self.sent.configure(state="disabled")
        self.outgoing.configure(text="")

    # Where to go to obtain each credential. Opened in the browser from the
    # settings page so nobody has to hunt for them.
    HELP_URLS = {
        "deepl_key": "https://www.deepl.com/your-account/keys",
        "google_cloud_key": "https://console.cloud.google.com/apis/credentials",
        "libretranslate_url": "https://github.com/LibreTranslate/LibreTranslate",
        "mymemory_email": "https://mymemory.translated.net/doc/usagelimits.php",
    }

    # key, kind. Labels are the config key itself: it matches config.json and
    # the README, so there is one name to learn rather than three.
    SETTINGS = [
        ("sec_backends", [
            ("deepl_key", "str"), ("google_cloud_key", "str"),
            ("libretranslate_url", "str"), ("libretranslate_key", "str"),
            ("mymemory_email", "str"),
        ]),
        ("sec_behaviour", [
            ("interval", "float"), ("idle_interval", "float"),
            ("skip_when_unanchored", "bool"), ("require_plausible_text", "bool"),
            ("identical_lines", ("collapse", "hide", "show")),
            ("source_lang", "str"), ("fallback_source", "str"),
            ("retry_untranslated", "bool"), ("keep_speaker", "bool"),
            ("keep_brackets", "bool"), ("keep_latin_outgoing", "bool"),
            ("autostart", "bool"),
        ]),
        # upscale and threshold are deliberately not here. They are
        # developer knobs with no feedback loop for a user -- measured,
        # upscale 2 is slower than 3 and 4 is no better, all three read the
        # same lines -- so exposing them only invites breaking the OCR.
        # They remain editable in config.json.
        ("sec_ocr", [
            ("ocr_lang", "ocrlang"), ("tesseract_cmd", "str"),
        ]),
    ]

    def _build_settings(self, nb) -> None:
        page = ttk.Frame(nb, padding=6)
        nb.add(page, text=t("tab_settings"))

        canvas = tk.Canvas(page, highlightthickness=0,
                           background=PALETTE.get("panel", PALETTE["bg"]))
        bar = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
        body = ttk.Frame(canvas)
        body.bind("<Configure>",
                  lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        window = canvas.create_window((0, 0), window=body, anchor="nw")
        # Stretch the inner frame to the canvas, otherwise widening the window
        # exposes bare canvas beside it.
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")

        self.setting_vars: dict[str, tuple[str, object]] = {}
        self.chain_label = None
        for section, fields in self.SETTINGS:
            ttk.Label(body, text=t(section),
                      font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(10, 2))
            if section == "sec_backends":
                # A comma-separated text field meant typing internal codes
                # exactly right; a typo silently dropped a backend. Tick and
                # reorder instead.
                self.chain_frame = ttk.Frame(body)
                self.chain_frame.pack(fill="x", pady=(0, 6))
                self.provider_order = list(self.cfg.providers) + [
                    k for k in PROVIDERS if k not in self.cfg.providers
                ]
                self.provider_on = {
                    k: tk.BooleanVar(value=k in self.cfg.providers)
                    for k in self.provider_order
                }
                self._build_provider_rows()
                self.chain_label = ttk.Label(body, text="", foreground=PALETTE["dim"])
                self.chain_label.pack(anchor="w", pady=(0, 6))
            for key, kind in fields:
                row = ttk.Frame(body)
                row.pack(fill="x", pady=1)
                ttk.Label(row, text=key, width=22, anchor="w").pack(side="left")
                value = getattr(self.cfg, key)
                # Everything else in the app writes through on change, so
                # these do too. Entries wait for focus-out or Return, since
                # saving each keystroke would store "1." midway through 1.5.
                if kind == "ocrlang":
                    var = tk.StringVar(value=str(value))
                    ttk.Combobox(row, textvariable=var, width=18,
                                 values=ocr_lang_choices()).pack(side="left")
                    ttk.Label(row, text=t("ocr_lang_hint"),
                              foreground=PALETTE["dim"]).pack(side="left", padx=6)
                elif kind == "bool":
                    var = tk.BooleanVar(value=bool(value))
                    ttk.Checkbutton(row, variable=var,
                                    command=self._save_settings).pack(side="left")
                elif isinstance(kind, tuple):
                    var = tk.StringVar(value=str(value))
                    combo = ttk.Combobox(row, textvariable=var, values=list(kind),
                                         state="readonly", width=16)
                    combo.pack(side="left")
                    combo.bind("<<ComboboxSelected>>",
                               lambda _e: self._save_settings())
                else:
                    shown = ", ".join(value) if kind == "csv" else str(value)
                    var = tk.StringVar(value=shown)
                    entry = ttk.Entry(row, textvariable=var, width=44)
                    entry.pack(side="left")
                    entry.bind("<FocusOut>", lambda _e: self._save_settings())
                    entry.bind("<Return>", lambda _e: self._save_settings())
                url = self.HELP_URLS.get(key)
                if url:
                    link = ttk.Label(row, text=t("get_key"),
                                     foreground=PALETTE["accent"], cursor="hand2")
                    link.pack(side="left", padx=6)
                    link.bind("<Button-1>", lambda _e, u=url: self._open_url(u))
                self.setting_vars[key] = (kind, var)

        ttk.Label(body, text=t("sec_glossary"),
                  font=("TkDefaultFont", 10, "bold")).pack(anchor="w", pady=(12, 2))
        self.glossary_box = tk.Text(body, height=8, width=52,
                                    font=("TkFixedFont", self.cfg.font_size))
        style_text(self.glossary_box)
        self.glossary_box.insert("1.0", "\n".join(self.cfg.glossary))
        self.glossary_box.pack(anchor="w")
        self.glossary_box.bind("<FocusOut>", lambda _e: self._save_settings())

        actions = ttk.Frame(body)
        actions.pack(anchor="w", pady=10)
        ttk.Label(actions, text=t("autosave_hint"),
                  foreground=PALETTE["dim"]).pack(side="left", padx=(0, 10))
        ttk.Button(actions, text=t("reload_cfg"),
                   command=self._reload_settings).pack(side="left", padx=6)

    def _build_provider_rows(self) -> None:
        for child in self.chain_frame.winfo_children():
            child.destroy()
        self.provider_result = {}
        for i, key in enumerate(self.provider_order):
            cls = PROVIDERS[key]
            row = ttk.Frame(self.chain_frame)
            row.pack(fill="x")
            ttk.Checkbutton(row, variable=self.provider_on[key], width=2,
                            command=self._save_settings).pack(side="left")
            ttk.Label(row, text=f"{i + 1}.", width=3).pack(side="left")
            ttk.Label(row, text=cls.name, width=15, anchor="w").pack(side="left")
            ttk.Label(row, text=key, width=16, anchor="w",
                      foreground=PALETTE["dim"]).pack(side="left")
            ttk.Button(row, text="\u25b2", width=3,
                       command=lambda k=key: self._move_provider(k, -1)).pack(side="left")
            ttk.Button(row, text="\u25bc", width=3,
                       command=lambda k=key: self._move_provider(k, 1)).pack(side="left")
            ttk.Button(row, text=t("test"), width=6,
                       command=lambda k=key: self._test_provider(k)).pack(side="left", padx=4)
            self.provider_result[key] = ttk.Label(row, text="",
                                                  foreground=PALETTE["dim"])
            self.provider_result[key].pack(side="left", padx=4)

    def _test_provider(self, key: str) -> None:
        """Send one short string through a single backend and show the answer.

        Keys cannot be checked by reading them, and a backend that is merely
        listed proves nothing, so each row can be exercised on demand.
        """
        self.provider_result[key].configure(text=t("testing"),
                                            foreground=PALETTE["dim"])

        def run():
            prov = PROVIDERS[key](self.cfg)
            if not prov.available():
                self.q.put(("provtest", (key, False, t("not_configured"))))
                return
            probe = "good morning"
            try:
                out, _ = prov.translate(probe, "en", self.cfg.target_lang)
            except Exception as exc:
                self.q.put(("provtest", (key, False, short_err(exc, 60))))
                return
            # Show both halves. The answer comes back in the chat target
            # language, so on its own it reads as a stray foreign string with
            # no hint of what was asked.
            self.q.put(("provtest", (key, True, f"{probe} \u2192 {out[:34]}")))

        threading.Thread(target=run, daemon=True).start()

    def _move_provider(self, key: str, delta: int) -> None:
        i = self.provider_order.index(key)
        j = max(0, min(len(self.provider_order) - 1, i + delta))
        if i == j:
            return
        self.provider_order.insert(j, self.provider_order.pop(i))
        self._build_provider_rows()
        self._save_settings()

    @staticmethod
    def _open_url(url: str) -> None:
        import webbrowser

        webbrowser.open(url)

    def _save_settings(self) -> None:
        changed = []
        for key, (kind, var) in self.setting_vars.items():
            raw = var.get()
            try:
                if kind == "bool":
                    value = bool(raw)
                elif kind == "int":
                    value = int(str(raw).strip())
                elif kind == "float":
                    value = float(str(raw).strip())
                elif kind == "csv":
                    value = [x.strip() for x in str(raw).split(",") if x.strip()]
                else:
                    value = str(raw).strip()
            except ValueError:
                continue                      # leave a malformed field alone
            if getattr(self.cfg, key) != value:
                setattr(self.cfg, key, value)
                changed.append(key)
        # Filling in a credential and then wondering why nothing changed is
        # the obvious trap here, so a backend that just became usable joins
        # the chain at the front by itself.
        CREDENTIALS = {"deepl": "deepl_key", "google_cloud": "google_cloud_key",
                       "libretranslate": "libretranslate_url"}
        for key, field_name in CREDENTIALS.items():
            if getattr(self.cfg, field_name, "").strip() and not self.provider_on[key].get():
                self.provider_on[key].set(True)
                self.provider_order.remove(key)
                self.provider_order.insert(0, key)
                self._build_provider_rows()
        chain = [k for k in self.provider_order if self.provider_on[k].get()]
        if chain and chain != self.cfg.providers:
            self.cfg.providers = chain
            changed.append("providers")
        gloss = [x.strip() for x in self.glossary_box.get("1.0", tk.END).splitlines()
                 if x.strip()]
        if gloss != self.cfg.glossary:
            self.cfg.glossary = gloss
            changed.append("glossary")
        if changed:
            self.cfg.save_fields(*changed)
            self.worker.reload.set()
        self.status.configure(text=t("saved"))
        self._show_chain()

    def _reload_settings(self) -> None:
        fresh = Config.load()
        self.provider_order = list(fresh.providers) + [
            k for k in PROVIDERS if k not in fresh.providers
        ]
        for k in self.provider_order:
            self.provider_on.setdefault(k, tk.BooleanVar())
            self.provider_on[k].set(k in fresh.providers)
        self._build_provider_rows()
        for key, (kind, var) in self.setting_vars.items():
            value = getattr(fresh, key)
            var.set(", ".join(value) if kind == "csv" else value)
        self.glossary_box.delete("1.0", tk.END)
        self.glossary_box.insert("1.0", "\n".join(fresh.glossary))

    def _show_chain(self) -> None:
        if self.chain_label is None or self.worker.translator is None:
            return
        parts = [f"{name} [{state}]"
                 for name, state in self.worker.translator.chain_status()]
        self.chain_label.configure(text="  ".join(parts))

    def _show_engine(self) -> None:
        """Report the engine that would answer right now, not the last one used.

        Reporting the last provider left a bare dash until something had been
        translated, which reads like a fault, and the cooldown countdown only
        moved when a translation happened to run.
        """
        tr = self.worker.translator
        if tr is None:
            self.engine.configure(text=t("engine_none"), foreground=PALETTE["dim"])
            return
        # Ask the chain who would answer. This used to be hard-coded to
        # Google/MyMemory from before backends were pluggable, so configuring
        # DeepL changed nothing on screen.
        ready = tr.ready_provider()
        left = tr.cooldown_left()
        if ready is None:
            text = t("engine_none")
        else:
            text = t("engine", name=ready.name)
        waiting = [f"{p.name} {p.cooldown_left()}s" for p in tr.providers
                   if p.available() and p.cooldown_left()]
        if waiting:
            text += "  \u00b7  " + ", ".join(waiting)
        self.engine.configure(
            text=text,
            foreground=PALETTE["warn"] if (waiting or ready is None) else PALETTE["dim"]
        )

    def _change_ui_lang(self, _event=None) -> None:
        chosen = self.ui_box.get()
        code = next((c for c, name in UI_LANGUAGES if name == chosen), "en")
        if code == self.cfg.ui_lang:
            return
        self.cfg.ui_lang = code
        self.cfg.save_fields("ui_lang")
        set_ui_lang(code)
        # Rebuilding is simpler than retranslating every widget in place, and
        # the transcript is carried across so nothing visible is lost.
        kept = self.output.get("1.0", tk.END).rstrip("\n")
        for child in self.root.winfo_children():
            child.destroy()
        self._build()
        if kept:
            self.output.configure(state="normal")
            self.output.insert(tk.END, kept + "\n")
            self.output.see(tk.END)
            self.output.configure(state="disabled")

    def _build_tab_filters(self) -> None:
        """One checkbox per detected tab; unticking skips translating it."""
        for child in self.filters.winfo_children():
            child.destroy()
        self.tab_vars = {}
        if not self.cfg.tabs:
            ttk.Label(
                self.filters, text=t("no_tabbar_yet"), foreground=PALETTE["err"]
            ).pack(side="left")
            return
        ttk.Label(self.filters, text=t("translate_tabs"),
                  foreground=PALETTE["dim"]).pack(side="left")
        for tab in self.cfg.tabs:
            name = tab["name"]
            var = tk.BooleanVar(value=not tab_is_muted(name, self.cfg.tabs_disabled))
            self.tab_vars[name] = var
            box = ttk.Checkbutton(
                self.filters, text=name, variable=var,
                command=lambda n=name: self._toggle_tab(n),
            )
            box.pack(side="left", padx=3)
            # Calibrating while a private conversation is open records it as a
            # channel. Let it be dropped here instead of by editing the JSON.
            box.bind("<Button-3>", lambda _e, n=name: self._forget_tab(n))
            # OCR will not always read a label cleanly (Genera for General),
            # and the name is what the filter matches on, so let it be fixed
            # by hand rather than re-running calibration.
            box.bind("<Double-Button-1>", lambda _e, n=name: self._rename_tab(n))
        ttk.Label(self.filters, text=t("tabs_hint2"),
                  foreground=PALETTE["dim"]).pack(side="left", padx=(8, 0))

    def _repick(self) -> None:
        self._auto_before_pick = self.auto_var.get()
        self.auto_var.set(False)
        self._toggle_auto()
        self.status.configure(text=t("capturing"))
        self.worker.snapshot.set()

    def _on_snapshot(self, image) -> None:
        saved = run_picker(image, self.cfg, parent=self.root)
        if saved:
            self.tab_names = [x["name"] for x in self.cfg.tabs]
            self._build_tab_filters()
            self.worker.reload.set()
            found = check_anchor(self.cfg)
            if found:
                dx, dy, score = found
                verdict = t("stable") if score >= 0.85 else (
                    t("usable") if score >= self.cfg.anchor_min_score else t("too_low"))
                self.status.configure(
                    text=t("repicked_score", score=score, verdict=verdict))
            else:
                self.status.configure(text=t("repicked"))
        else:
            self.status.configure(text=t("pick_cancelled"))
        if getattr(self, "_auto_before_pick", True):
            self.auto_var.set(True)
            self._toggle_auto()

    def _change_langs(self, _event=None) -> None:
        target = lang_code(self.target_box.get())
        outgoing = lang_code(self.outgoing_box.get())
        if not target or not outgoing:
            return
        if (target, outgoing) == (self.cfg.target_lang, self.cfg.outgoing_lang):
            return
        self.cfg.target_lang, self.cfg.outgoing_lang = target, outgoing
        self.cfg.save_fields("target_lang", "outgoing_lang")
        self.status.configure(text=t("langs_changed", target=target, outgoing=outgoing))

    def _rename_tab(self, name: str) -> None:
        from tkinter import simpledialog

        fresh = simpledialog.askstring(t("rename_tab"), t("rename_tab"),
                                       initialvalue=name, parent=self.root)
        if not fresh or fresh == name:
            return
        for tab in self.cfg.tabs:
            if tab.get("name") == name:
                tab["name"] = fresh
        self.cfg.tabs_disabled = [
            fresh if same_tab(x, name) else x for x in self.cfg.tabs_disabled
        ]
        self.cfg.save_fields("tabs", "tabs_disabled")
        self._build_tab_filters()

    def _forget_tab(self, name: str) -> None:
        self.cfg.tabs = [x for x in self.cfg.tabs if x.get("name") != name]
        self.cfg.tabs_disabled = [
            x for x in self.cfg.tabs_disabled if not same_tab(x, name)
        ]
        self.cfg.save_fields("tabs", "tabs_disabled")
        self._build_tab_filters()
        self.status.configure(text=t("tab_removed", name=name))

    def _toggle_tab(self, name: str) -> None:
        disabled = [x for x in self.cfg.tabs_disabled if not tab_is_muted(name, [x])]
        if not self.tab_vars[name].get():
            disabled.append(name)
        self.cfg.tabs_disabled = sorted(set(disabled))
        self.cfg.save_fields("tabs_disabled")

    def _toggle_auto(self) -> None:
        if self.auto_var.get():
            self.worker.enabled.set()
        else:
            self.worker.enabled.clear()

    def _clear(self) -> None:
        self.output.configure(state="normal")
        self.output.delete("1.0", tk.END)
        self.output.configure(state="disabled")

    def _append(self, text: str, tag: str) -> None:
        self.output.configure(state="normal")
        self.output.insert(tk.END, text + "\n", tag)
        self.output.see(tk.END)
        self.output.configure(state="disabled")

    def _translate_outgoing(self) -> str:
        text = self.input.get("1.0", tk.END).strip()
        if not text or self.worker.translator is None:
            return "break"
        self.outgoing.configure(text=t("translating"))
        self.worker.translate_outgoing(text, self._outgoing_done)
        return "break"

    def _outgoing_done(self, out: str) -> None:
        # Keep what you typed in the box and log the result below it, rather
        # than overwriting the input: pressing Ctrl+Enter twice used to
        # translate the translation.
        self.root.clipboard_clear()
        self.root.clipboard_append(out)
        source = self.input.get("1.0", tk.END).strip()
        self.sent.configure(state="normal")
        self.sent.insert(tk.END, f"  {source}\n", "src")
        self.sent.insert(tk.END, f"\u2192 {out}\n", "dst")
        self.sent.see(tk.END)
        self.sent.configure(state="disabled")
        self.outgoing.configure(text=t("copied"))
        self._show_engine()

    def _drain(self) -> None:
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "lines":
                    tab, pairs, detected = payload
                    if detected:
                        self.detected.configure(text=t("detected", lang=detected))
                    if tab and tab != self._last_tab:
                        self._append(f"── {tab} ──", "tab")
                        self._last_tab = tab
                    self._show_engine()
                    for src, dst in pairs:
                        if same_text(src, dst):
                            if self.cfg.identical_lines == "hide":
                                continue
                            if self.cfg.identical_lines == "collapse":
                                self._append(f"  {src}", "src")
                                continue
                        self._append(f"  {src}", "src")
                        self._append(f"→ {dst}", "dst")
                elif kind == "status":
                    self.status.configure(text=payload)
                elif kind == "info":
                    self.status.configure(text=payload)
                elif kind == "error":
                    self._append(f"! {payload}", "meta")
                elif kind == "fatal":
                    self._append(f"!! {payload}", "meta")
                    self.status.configure(text=t("cannot_capture"), foreground=PALETTE["err"])
                elif kind == "provtest":
                    key, ok, text = payload
                    label = self.provider_result.get(key)
                    if label is not None:
                        label.configure(
                            text=("\u2713 " if ok else "\u2717 ") + text,
                            foreground=PALETTE["dst"] if ok else PALETTE["err"],
                        )
                elif kind == "tabs":
                    # Live list drives nothing in the UI: only the fixed
                    # channels from calibration get a checkbox, because a
                    # private tab's label can be clipped by the game.
                    self.tab_names = payload
                elif kind == "snapshot":
                    self._on_snapshot(payload)
                elif kind == "outgoing":
                    out, callback = payload
                    callback(out)
        except queue.Empty:
            pass
        self._show_engine()
        self._show_chain()
        self.root.after(100, self._drain)

    def run(self) -> None:
        # Wayland has no way for us to grab a global hotkey, so expose a signal
        # instead: bind a GNOME shortcut to `pkill -USR1 -f regnum_translator`
        # and it fires one translation pass without leaving the game.
        try:
            import signal

            signal.signal(signal.SIGUSR1, lambda *_a: self.worker.once.set())
        except (ImportError, ValueError, AttributeError):
            pass
        try:
            self.root.mainloop()
        finally:
            self.worker.stopped.set()


# ======================================================================
# REGION PICKER
# ======================================================================
PICK_STEPS = [("step_chat", "#00ff6a"), ("step_tabbar", "#ffd400")]


def _apply_pick(cfg: Config, full: Image.Image, picked: list[list[int]]) -> None:
    """Store the two rectangles, cut the tab-bar template, name the tabs."""
    cfg.region, cfg.tabbar = picked[0], picked[1]

    # Freehand rectangles overlap by a few pixels easily, and any slice of the
    # tab bar left inside the chat region becomes a junk OCR line every pass.
    # Push the top below the bar, keeping the bottom where it was put.
    bar_bottom = cfg.tabbar[1] + cfg.tabbar[3]
    if cfg.region[1] < bar_bottom:
        bottom = cfg.region[1] + cfg.region[3]
        cfg.region[1] = bar_bottom + 1
        cfg.region[3] = max(20, bottom - cfg.region[1])

    tx, ty, tw, th = cfg.tabbar
    strip = full.crop((tx, ty, tx + tw, ty + th))

    # Anchor on the gutter beside the text area, not on the tab bar.
    left, gw, gh = cfg.anchor_gutter
    ax = max(0, cfg.region[0] - left)
    cfg.anchor_rect = [ax, cfg.region[1], gw, gh]
    full.crop((ax, cfg.region[1], ax + gw, cfg.region[1] + gh)
              ).convert("L").save(TEMPLATE_PATH)

    # Name the tabs by OCR'ing each label box once, here, not per frame.
    ocr = Ocr(cfg)
    cfg.tabs = [
        {"name": read_tab_name(ocr, strip, x0, x1, cfg, i), "x0": x0, "x1": x1}
        for i, (x0, x1) in enumerate(segment_tabs(strip))
    ]
    cfg.save_fields("region", "tabbar", "tabs", "anchor_rect")


def run_picker(full: Image.Image, cfg: Config, parent=None) -> bool:
    """Drag two rectangles over `full`. Returns True once both are stored.

    Used both by --pick-region and by the button in the app, so it has to work
    as its own root window and as a modal child of the running UI.
    """
    standalone = parent is None
    root = tk.Tk() if standalone else tk.Toplevel(parent)
    init_palette(root)
    scale = min(1.0, 1400 / full.width, 800 / full.height)
    view = full.resize((int(full.width * scale), int(full.height * scale)), Image.LANCZOS)

    from PIL import ImageTk

    photo = ImageTk.PhotoImage(view, master=root)
    # Nobody can guess that this takes two drags, or what belongs in each
    # box, so the window says so and recolours itself per step.
    panel = PALETTE.get("panel", PALETTE["bg"])
    root.configure(background=panel)
    header = tk.Frame(root, padx=10, pady=8, background=panel)
    header.pack(fill="x")
    title_row = tk.Frame(header, background=panel)
    title_row.pack(fill="x")
    # The step colours are picked to stand out as rectangles over a dark
    # screenshot; as text on the window background they are barely legible.
    # Keep them as a swatch and set the heading in near-black.
    swatch = tk.Label(title_row, text=" ", width=2, relief="solid", borderwidth=1)
    swatch.pack(side="left", padx=(0, 6))
    step_lbl = tk.Label(title_row, text="", font=("TkDefaultFont", 11, "bold"),
                        anchor="w", justify="left",
                        fg=PALETTE["fg"], background=panel)
    step_lbl.pack(side="left", fill="x")
    detail_lbl = tk.Label(header, text="", anchor="w", justify="left",
                          wraplength=820, fg=PALETTE["detail"], background=panel)
    detail_lbl.pack(fill="x", pady=(4, 0))

    def show_step(i: int) -> None:
        key, color = PICK_STEPS[i]
        swatch.configure(background=color)
        step_lbl.configure(text=f"{t('pick_of', n=i + 1)} — {t(key)}")
        detail_lbl.configure(
            text=t("pick_detail_chat" if i == 0 else "pick_detail_tabbar")
        )

    show_step(0)
    canvas = tk.Canvas(root, width=view.width, height=view.height, cursor="cross")
    canvas.pack()
    canvas.create_image(0, 0, anchor="nw", image=photo)
    canvas.image = photo                      # keep a reference alive

    picked: list[list[int]] = []
    state = {"x": 0, "y": 0, "rect": None}
    root.title(t("pick_title"))

    def on_press(ev):
        state["x"], state["y"] = ev.x, ev.y
        state["rect"] = canvas.create_rectangle(
            ev.x, ev.y, ev.x, ev.y, outline=PICK_STEPS[len(picked)][1], width=2
        )

    def on_drag(ev):
        canvas.coords(state["rect"], state["x"], state["y"], ev.x, ev.y)

    def on_release(ev):
        xs, ys = sorted([state["x"], ev.x]), sorted([state["y"], ev.y])
        x0, y0 = int(xs[0] / scale), int(ys[0] / scale)
        x1, y1 = int(xs[1] / scale), int(ys[1] / scale)
        if x1 - x0 < 8 or y1 - y0 < 4:
            canvas.delete(state["rect"])      # stray click, not a drag
            return
        picked.append([x0, y0, x1 - x0, y1 - y0])
        if len(picked) < len(PICK_STEPS):
            show_step(len(picked))
        else:
            root.destroy()

    tk.Label(root, text=t("pick_footer"), fg=PALETTE["dim"],
             background=panel, pady=6).pack(fill="x")
    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.bind("<Escape>", lambda _e: root.destroy())

    if standalone:
        root.mainloop()
    else:
        root.transient(parent)
        root.grab_set()
        parent.wait_window(root)

    if len(picked) < len(PICK_STEPS):
        return False
    _apply_pick(cfg, full, picked)
    return True


def check_anchor(cfg: Config) -> tuple[int, int, float] | None:
    """Re-grab and re-locate, so calibration can be judged immediately."""
    try:
        backend = make_backend(cfg)
    except Exception:
        return None
    try:
        pad = cfg.anchor_search
        ar = cfg.anchor_rect or cfg.tabbar
        bx = min(cfg.region[0], cfg.tabbar[0], ar[0])
        by = max(0, min(cfg.region[1], cfg.tabbar[1], ar[1]) - pad)
        bw = max(cfg.region[0] + cfg.region[2], cfg.tabbar[0] + cfg.tabbar[2],
                 ar[0] + ar[2]) - bx
        bh = (cfg.region[1] + cfg.region[3] + 8) - by
        band = backend.grab([bx, by, bw, bh])
        return TabBar(cfg).locate(band, bx, by, wide=True)
    except Exception:
        return None
    finally:
        backend.close()


def list_windows(cfg: Config) -> int:
    """Print the windows matching the title, to confirm the right one is used."""
    saved, cfg.backend = cfg.backend, "x11window"
    try:
        backend = make_backend(cfg)
    except Exception as exc:
        print(f"cannot enumerate windows: {short_err(exc)}")
        return 1
    finally:
        cfg.backend = saved
    rows = backend.describe_candidates()
    chosen = hex(backend._win.id)
    print(f"window_title = {cfg.window_title!r}")
    print(f"window_pick  = {cfg.window_pick!r}   window_id = {cfg.window_id!r}\n")
    print(f"{'idx':>3}  {'id':>12}  {'position':>13}  {'size':>11}   ")
    for i, r in enumerate(rows):
        mark = "  <- selected" if r["id"] == chosen else ""
        print(f"{i:>3}  {r['id']:>12}  {r['x']:>6},{r['y']:<6}  "
              f"{r['w']:>5}x{r['h']:<5}{mark}")
    backend.close()
    if len(rows) > 1:
        print("\nTo pin one of them, set window_pick in the config to its idx,")
        print("or to leftmost / rightmost / topmost / bottommost -- those survive")
        print("a restart, while window ids do not.")
    return 0


def find_tab_bar(full: Image.Image, min_boxes: int = 4,
                 near: tuple[int, int] | None = None,
                 span: int = 90) -> list[tuple[int, int, int, int]]:
    """Candidate tab-bar rects, one per scan origin, found by structure alone.

    Hand framing keeps going wrong -- a bar recorded as 857x111 segments into
    nothing usable -- so scan for rows that actually split into tab labels.
    Several origins can look equally good structurally while differing a lot
    once the labels are read (too far right clips "Warmaster" to "armaster",
    too far left swallows the scroll gutter), so every origin is returned and
    the choice is made on how well the names read.
    """
    # Other panels have rows that segment like a tab bar -- the quest list
    # produced "Fort / Meden" from the top of the screen -- so when there is
    # an existing calibration, search around it instead of the whole window.
    if near:
        # Only nudge: other panels segment like a tab bar and read as real
        # words -- the fort list gave "Algaros / Herbred / Fort" -- so a wide
        # search picks the wrong one. This fixes a framing error of a few
        # pixels, it does not find the chat panel from scratch.
        nx, ny = near
        origins = [nx]
        y_lo, y_hi = max(0, ny - 12), min(full.height - 40, ny + 12)
    else:
        origins = [10, 20, 25, 30, 35, 40, 50]
        y_lo, y_hi = int(full.height * 0.3), full.height - 40

    per_origin: dict[int, tuple] = {}
    for x0 in origins:
        for width in (300, 380, 460):
            for y in range(y_lo, y_hi, 2):
                boxes = segment_tabs(full.crop((x0, y, x0 + width, y + 28)))
                if len(boxes) < min_boxes:
                    continue
                cand = (len(boxes), y, x0, width, boxes)
                keep = per_origin.get(x0)
                if keep is None or cand[0] > keep[0]:
                    per_origin[x0] = cand
    out = []
    for x0, (count, y, _x, _w, boxes) in sorted(per_origin.items()):
        out.append((x0, y - 2, x0 + boxes[-1][1] + 12 - x0, 30))
    return out


def plausible_name(name: str) -> bool:
    """Whether a label reads as a word rather than as scattered glyphs.

    Counting letters is not enough: "C om ee" is five letters and all of them
    alphabetic, so it passed and the band that produced it won. Score the
    longest unbroken run instead -- a correct label has one.
    """
    words = [w for w in name.split() if w.isalpha()]
    return bool(words) and max(len(w) for w in words) >= 4


def refine_tab_bar(full: Image.Image, candidates: list[tuple[int, int, int, int]],
                   ocr: "Ocr", cfg: "Config") -> tuple[int, int, int, int] | None:
    """Pick the rect whose labels actually read as words.

    Segmentation finds rows from box shapes alone, but OCR needs whole glyphs
    including descenders, so the band that splits cleanly sits a few pixels
    off the one that reads. Scored on how many labels come back looking like
    words, which also settles the horizontal origin.
    """
    best = (-1, 0, None)
    for tx, ty, tw, _th in candidates:
        for y in range(ty - 1, ty + 6):
            for h in (30, 32, 34):
                strip = full.crop((tx, y, tx + tw, y + h))
                boxes = segment_tabs(strip)
                if len(boxes) < 4:
                    continue
                names = [read_tab_name(ocr, strip, a, b, cfg, i)
                         for i, (a, b) in enumerate(boxes)]
                good = sum(plausible_name(nm) for nm in names)
                letters = sum(sum(c.isalpha() for c in nm) for nm in names)
                if (good, letters) > (best[0], best[1]):
                    best = (good, letters, (tx, y, tw, h))
    return best[2]


def auto_calibrate(cfg: Config, full: Image.Image) -> str:
    """Re-derive the tab bar and the anchor, keeping the chat area's bottom.

    The bottom edge is the one thing hand framing gets right -- the panel is
    anchored there and it is plainly visible -- so it is preserved and only
    the fragile parts are recomputed.
    """
    near = (cfg.tabbar[0], cfg.tabbar[1]) if len(cfg.tabbar) == 4 else None
    candidates = find_tab_bar(full, near=near)
    if not candidates and near:
        candidates = find_tab_bar(full)        # fall back to the whole window
    if not candidates:
        return "no tab bar found"
    bar = refine_tab_bar(full, candidates, Ocr(cfg), cfg)
    if bar is None:
        return "no readable tab bar found"
    tx, ty, tw, th = bar
    bottom = (cfg.region[1] + cfg.region[3]) if cfg.region else full.height - 60
    top = ty + th + 1
    if bottom - top < 40:
        bottom = min(full.height - 10, top + 160)
    rx = max(0, tx - 10)
    rw = max(tw + 40, cfg.region[2] if cfg.region else tw + 40)
    rw = min(rw, full.width - rx)
    cfg.tabbar = [tx, ty, tw, th]
    cfg.region = [rx, top, rw, bottom - top]

    left, gw, gh = cfg.anchor_gutter
    ax = max(0, rx - left)
    cfg.anchor_rect = [ax, top, gw, min(gh, bottom - top)]
    full.crop((ax, top, ax + gw, top + cfg.anchor_rect[3])).convert("L").save(TEMPLATE_PATH)

    ocr = Ocr(cfg)
    strip = full.crop((tx, ty, tx + tw, ty + th))
    cfg.tabs = [
        {"name": read_tab_name(ocr, strip, x0, x1, cfg, i), "x0": x0, "x1": x1}
        for i, (x0, x1) in enumerate(segment_tabs(strip))
    ]
    cfg.save_fields("tabbar", "region", "anchor_rect", "tabs")
    return (f"tabbar={cfg.tabbar} region={cfg.region} "
            f"tabs={[t['name'] for t in cfg.tabs]}")


def pick_region(cfg: Config) -> None:
    backend = make_backend(cfg, verbose=True)
    full = backend.grab_full()
    backend.close()

    if not run_picker(full, cfg):
        print("cancelled (needs both rectangles), config unchanged")
        return

    print(f"\nregion = {cfg.region}")
    print(f"tabbar = {cfg.tabbar}  -> {TEMPLATE_PATH.name}")
    print(f"detected {len(cfg.tabs)} tabs: " + ", ".join(t["name"] for t in cfg.tabs))
    print(f"written to {CONFIG_PATH.name} (edit the names if OCR got them wrong)")

    print("\n--- self check ---")
    if len(cfg.tabs) < 2:
        print(f"! only {len(cfg.tabs)} tab(s) segmented; the tab bar may be framed too narrow")
    found = check_anchor(cfg)
    if found is None:
        print("could not re-capture to verify")
        return
    dx, dy, score = found
    print(f"re-located: x{dx:+d} y{dy:+d}px, correlation {score:.3f}")
    if score >= 0.85:
        print("OK - solid, just run ./run.sh")
    elif score >= cfg.anchor_min_score:
        print("~ usable; framing the bar alone (no surrounding scene) is steadier")
    else:
        print("FAIL - too low to anchor. Usual causes:")
        print("   - box too tall/wide, including translucent area that changes with the scene")
        print("   - box too narrow, covering only one or two tabs")
        print("   - top/bottom edges cut off (also breaks active-tab detection)")
        print("   see docs/pick-region-example.png and try again")


# ======================================================================
# SELF TEST
# ======================================================================
def selftest(cfg: Config) -> int:
    print(f"config      : {CONFIG_PATH}")
    print(f"backend     : {cfg.backend}")
    print(f"region      : {cfg.region}")
    try:
        backend = make_backend(cfg, verbose=True)
    except CaptureError as exc:
        print(f"\nFAIL: {exc}")
        return 1

    full = backend.grab_full()
    crop = backend.grab()
    out_full = CONFIG_PATH.with_name("selftest_full.png")
    out_crop = CONFIG_PATH.with_name("selftest_region.png")
    full.save(out_full)
    crop.save(out_crop)
    print(f"full frame  : {full.size} -> {out_full.name} {'(BLANK!)' if is_blank(full) else ''}")
    print(f"region crop : {crop.size} -> {out_crop.name}")

    tb = TabBar(cfg)
    if tb.configured:
        _ar = cfg.anchor_rect or cfg.tabbar
        bx = min(cfg.region[0], cfg.tabbar[0], _ar[0])
        by = max(0, min(cfg.region[1], cfg.tabbar[1], _ar[1]) - cfg.anchor_search)
        bw = max(cfg.region[0] + cfg.region[2], cfg.tabbar[0] + cfg.tabbar[2]) - bx
        bh = (cfg.region[1] + cfg.region[3] + cfg.anchor_search) - by
        band = backend.grab([bx, by, bw, bh])
        dx, shift, score = tb.locate(band, bx, by, wide=True)
        verdict = "OK" if score >= cfg.anchor_min_score else "too low, re-run --pick-region"
        if score < cfg.anchor_min_score:
            # Mirror the worker: a rejected match must not move the crop, or
            # the tab strip below gets read from the wrong place.
            dx = shift = 0
        print(f"anchor      : x{dx:+d} y{shift:+d}px, correlation {score:.3f} ({verdict})")
        print(f"anchor rect : {tb.anchor} -> {TEMPLATE_PATH.name}")
        print(f"tab bar     : {cfg.tabbar}")
        if score < cfg.anchor_min_score:
            print("              low score: template too thin, panel moved beyond "
                  "+/-%d px, or the game resolution changed" % cfg.anchor_search)

        # Segment live, the way the worker does, rather than trusting the list
        # frozen at calibration time.
        strip = tb.strip_of(band, bx, by, shift, dx)
        boxes = segment_tabs(strip)
        ocr_tabs = Ocr(cfg)
        names = [read_tab_name(ocr_tabs, strip, x0, x1, cfg, i)
                 for i, (x0, x1) in enumerate(boxes)]
        idx = tb.active_index(strip, boxes)
        active = names[idx] if idx is not None and idx < len(names) else None
        shown = ", ".join(f"[{nm}]" if i == idx else nm for i, nm in enumerate(names))
        print(f"tabs        : {shown}")
        print(f"active tab  : {active or 'undetermined'}")
        muted = [nm for nm in names if tab_is_muted(nm, cfg.tabs_disabled)]
        if muted:
            print(f"muted       : {', '.join(muted)}")
        if boxes and boxes[-1][1] >= strip.width - 2:
            print("              tab bar is full; names past the right edge are unreadable")
    else:
        print("anchor      : not calibrated (run --pick-region)")

    ocr = Ocr(cfg)
    ocr.preprocess(crop).save(CONFIG_PATH.with_name("selftest_ocr_input.png"))
    lines = ocr.read(crop)
    print(f"\nOCR ({cfg.ocr_lang}) read {len(lines)} line(s):")
    for line in lines:
        print(f"  {line}")

    if lines:
        tr = Translator(cfg)
        print(f"\ntranslated to {cfg.target_lang}:")
        for src, dst in zip(lines[:5], tr.translate_lines(lines[:5], cfg.target_lang)):
            print(f"  {src}\n  → {dst}")
    backend.close()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true", help="diagnose the capture / OCR / translation chain")
    ap.add_argument("--pick-region", action="store_true", help="drag-select the chat area and tab bar")
    ap.add_argument("--backend", choices=["auto", "mss", "x11window"], help="override the capture backend")
    ap.add_argument("--auto-calibrate", action="store_true",
                    help="find the chat panel's geometry without drag-selecting")
    ap.add_argument("--list-windows", action="store_true",
                    help="list the game windows matching the title")
    ap.add_argument("--profile", metavar="NAME",
                    help="use a separate config-NAME.json / tabbar-NAME.png pair")
    args = ap.parse_args()

    if args.profile:
        set_profile(args.profile)
    cfg = Config.load()
    if not cfg.ui_lang:
        cfg.ui_lang = default_ui_lang()
        cfg.save_fields("ui_lang")
    set_ui_lang(cfg.ui_lang)
    if args.backend:
        cfg.backend = args.backend
    if args.auto_calibrate:
        backend = make_backend(cfg, verbose=True)
        frame = backend.grab_full()
        backend.close()
        print(auto_calibrate(cfg, frame))
        found = check_anchor(cfg)
        if found:
            dx, dy, score = found
            print(f"re-located: x{dx:+d} y{dy:+d}px, correlation {score:.3f}")
        return 0
    if args.list_windows:
        return list_windows(cfg)
    if args.selftest:
        return selftest(cfg)
    if args.pick_region:
        pick_region(cfg)
        return 0
    App(cfg).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
