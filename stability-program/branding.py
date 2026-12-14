"""Opening screen and bottom banner."""
import base64
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from photo_data import PHOTO
from logo_data import LOGO

APP = "StabiliQ - Stability Program Manager"
CAPTION = "Developed by Mahaboob Subhani Sayed - Senior Pharmaceutical Professional"

def photo(size, data=PHOTO):
    pix = QPixmap()
    pix.loadFromData(base64.b64decode(data))
    return pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

def label(text="", style="", pix=None):
    w = QLabel(text)
    w.setAlignment(Qt.AlignCenter)
    w.setStyleSheet(style)
    if pix:
        w.setPixmap(pix)
    return w

def splash():
    d = QDialog()
    d.setWindowTitle(APP)
    lay = QVBoxLayout(d)
    lay.addWidget(label(APP, "font-size:22px; font-weight:bold; color:#0b3c78; padding:8px"))
    lay.addWidget(label(pix=photo(96, LOGO)))
    lay.addWidget(label(pix=photo(280)))
    lay.addWidget(label(CAPTION, "font-size:13px; padding:10px"))
    button = QPushButton("Continue")
    button.clicked.connect(lambda: d.accept())
    lay.addWidget(button, alignment=Qt.AlignCenter)
    run = getattr(d, "exec", None) or d.exec_
    run()

def icon():
    return QIcon(photo(256, LOGO))

def with_banner(content):
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.addWidget(content, 1)
    banner = QWidget()
    banner.setObjectName("banner")
    banner.setAttribute(Qt.WA_StyledBackground, True)
    banner.setStyleSheet("#banner { background:#0b3c78 } QLabel { color:white }")
    row = QHBoxLayout(banner)
    row.setContentsMargins(8, 4, 8, 4)
    row.addWidget(label(pix=photo(40, LOGO)))
    row.addWidget(label(APP))
    row.addStretch()
    row.addWidget(label(pix=photo(40)))
    row.addWidget(label(CAPTION))
    row.addStretch()
    lay.addWidget(banner)
    return page
