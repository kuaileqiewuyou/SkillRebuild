"""Embedded vector marks for the application and its controls."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel

BLUE = "#285DEC"
TEAL = "#069D8E"
NAVY = "#152541"
MUTED = "#61728D"
MARK = """<defs><linearGradient id="a" x2=".8" y2="1"><stop stop-color="#498CFF"/>
<stop offset="1" stop-color="#1445DA"/></linearGradient></defs>
<rect x="0" y="0" width="64" height="64" rx="16" fill="url(#a)"/>
<path d="M9 38 38 10 30 33Q21 30 9 38Z" fill="#FFF"/>
<path d="M41 15 53 39Q42 37 34 34Z" fill="#94E6FF"/>
<path d="M8 43Q20 35 33 41T56 43Q46 55 30 48T8 47Z" fill="white"/>"""

PATHS = {
    "desk": '<rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/>',
    "settings": '<path d="M4 6h4m5 0h7M4 12h9m5 0h2M4 18h3m5 0h8"/><circle cx="10" cy="6" r="2.3"/><circle cx="15.5" cy="12" r="2.3"/><circle cx="9" cy="18" r="2.3"/>',
    "history": '<path d="M3 4v5h5M3.5 8a9 9 0 1 1 0 8M12 7v5l3.4 2.4"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9 9a3.1 3.1 0 1 1 5 2.5Q12 12.5 12 14m0 3h.1"/>',
    "folder": '<path d="M3 18V6a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v1M3 18l2-8h17l-2 8q-.4 2-2 2H5q-2 0-2-2Z"/>',
    "offline": '<path d="m3 7 9-4 9 4-9 4Z M3 12l9 4 9-4M3 17l9 4 9-4"/>',
    "pilot": '<path d="M8 3h8m-6 0v6L4 19q-1 2 2 2h12q3 0 2-2L14 9V3M7 14h10"/>',
    "full": '<path d="M3 21V4M3 21h18M8 17v-4m5 4V8m5 9V4"/>',
    "start": '<path fill="white" stroke="white" d="M6 4.5q0-1.5 1.5-.7L20 11q1.3 1 0 2L7.5 20.2q-1.5.8-1.5-.7Z"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "refresh": '<path d="M4 4v6h6m10 10v-6h-6M4 9a8.5 8.5 0 0 1 16-1M4 16a8.5 8.5 0 0 0 16-1"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M4 16v4h16v-4"/>',
    "chart": '<path d="M3 20V4M3 20h18M6 15l5-5 4 3 6-8"/>',
    "doc": '<path d="M5 3h9l5 5v13H5zm9 0v5h5M9 12h6m-6 4h6"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.5"/>',
    "chip": '<rect x="5" y="5" width="14" height="14" rx="3"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>',
    "close": '<path d="M6 6l12 12M6 18 18 6"/>',
}


def render(body, width, height, w, h, ratio=2):
    raw = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}">{body}</svg>'
    pm = QPixmap(w * ratio, h * ratio)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(raw.encode())).render(painter, QRectF(0, 0, w * ratio, h * ratio))
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def logo(size, ratio=2):
    return render(MARK, 64, 64, size, size, ratio)


def glyph(name, color=MUTED, size=19):
    lines = f'<g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</g>'
    return render(lines, 24, 24, size, size)


def icon(name, color=MUTED, size=19):
    return QIcon(glyph(name, color, size))


def shore():
    body = """<defs>
      <linearGradient id="water" x2="0" y2="1"><stop stop-color="#D7EAFF"/><stop offset="1" stop-color="#FFFFFF"/></linearGradient>
      <linearGradient id="sky" x2="0" y2="1"><stop stop-color="#FFFFFF"/><stop offset="1" stop-color="#EBF5FF"/></linearGradient>
    </defs>
    <rect width="200" height="142" fill="url(#sky)"/>
    <circle cx="130" cy="64" r="26" fill="#E2EFFF"/>
    <g stroke="#91B2E4" stroke-width="1.3" stroke-linecap="round" fill="none">
      <path d="M39 36q4-1 7 3 1-5 6-6M60 26q4-1 7 3 1-5 6-6M67 47q3 0 5 2 1-3 4-4"/>
    </g>
    <path d="M0 99Q34 56 82 94Q123 104 170 72L200 84V127H0Z" fill="#E4EFFF"/>
    <path d="M64 108 105 91 148 85 167 92 200 97V121H64Z" fill="#B5D2FC"/>
    <g stroke="#7DA9ED" stroke-width="1.6" stroke-linejoin="round">
      <path fill="white" d="M113 96 119 48H130L137 94Z"/><path d="M118 59 132 54 133 63 117 69ZM115 80 134 72 135 81 114 90Z" fill="#8BB8F7" stroke="none"/>
      <path fill="white" d="M117 45V35H132V45ZM114 45H135V48H114Z"/>
      <path d="M115 35 124 28 134 35ZM124 28V23M124 36V45" fill="#7DA9ED"/>
    </g>
    <path d="M0 96C45 76 100 121 200 91V155H0Z" fill="#C9DFFF"/>
    <path d="M0 105C80 124 92 84 200 108V155H0Z" fill="url(#water)"/>
    <g stroke="white" stroke-width="1.5" fill="none"><path d="M-5 109Q40 121 90 110T205 112M-5 117Q40 129 90 118T205 120M-5 125Q40 137 90 126T205 128"/></g>"""
    widget = QLabel()
    widget.setPixmap(render(body, 200, 155, 200, 155))
    widget.setFixedSize(200, 155)
    return widget
