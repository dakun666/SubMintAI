"""Desktop controls and monochrome toolbar symbols."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


_PATHS = {
    'add': 'M10 3v14M3 10h14',
    'folder': 'M2 5Q2 3.5 3.5 3.5H8l2 2h6.5Q18 5.5 18 7v8q0 1.5-1.5 1.5h-13Q2 16.5 2 15ZM2 8h16',
    'settings': ('M8.5 2h3l.5 2 1.6.9 2-.6 1.6 2.6-1.5 1.5v2.9l1.5 1.5-1.6 2.7-2-.6-1.6.9-.5 2.2h-3'
                 'L8 15.8l-1.6-.9-2 .6-1.6-2.7 1.5-1.5V8.4L2.8 6.9l1.6-2.6 2 .6L8 4zM12.8 10a2.8 2.8 0 1 1-5.6 0a2.8 2.8 0 1 1 5.6 0'),
    'source': 'M4 3.5h12q2 0 2 2v9q0 2-2 2H4q-2 0-2-2v-9q0-2 2-2ZM5.5 10h2m3 0h4M5.5 13h6m2.5 0h.5',
    'up': 'M10 17V3M4 9l6-6 6 6',
    'down': 'M10 3v14M4 11l6 6 6-6',
    'remove': 'M4.5 4.5l11 11m0-11-11 11',
    'clear': 'M2.5 5h15M7 5V2.5h6V5M4.5 5l.8 12h9.4l.8-12M8 8.5v5M12 8.5v5',
    'start': 'M5 3.5l11 6.5-11 6.5z',
    'pause': 'M5.5 4h2.5v12H5.5zM12 4h2.5v12H12z',
    'open': 'M2 15V5q0-1.5 1.5-1.5H8l2 2h5q1.5 0 1.5 1.5v1.5M2 16.5l2.5-8H19l-2.5 8z',
    'drop': 'M10 2v10M6 8l4 4 4-4M2.5 12.5v3q0 2 2 2h11q2 0 2-2v-3',
}


def icon(name):
    result = QIcon()
    primary = name in ('start', 'pause')
    color = '#ffffff' if primary else '#747d89' if name == 'drop' else '#363c45'
    for mode, stroke in ((QIcon.Normal, color), (QIcon.Disabled, '#929aa6')):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
               f'<path d="{_PATHS[name]}" stroke="{stroke}" stroke-width="{1.1 if name == "drop" else 1.6}" '
               f'fill="{stroke if primary else "none"}" stroke-linecap="round" stroke-linejoin="round"/></svg>')
        image = QPixmap(96, 96)
        image.fill(Qt.transparent)
        with QPainter(image) as painter:
            QSvgRenderer(svg.encode()).render(painter)
        result.addPixmap(image, mode)
    return result


def stylesheet():
    return """
        QWidget#window, QDialog, QFrame#drop { background: #ffffff; color: #252930; }
        QFrame#toolbar { background: #fafafa; border-bottom: 1px solid #d4d7dc; }
        QFrame#inspector { background: #f7f8f9; border-left: 1px solid #d4d7dc; }
        QFrame#statusbar { background: #fafafa; border-top: 1px solid #d4d7dc; min-height: 32px; }
        QFrame#toolbar QFrame[frameShape="5"] { background: #d4d7dc; border: none; max-width: 1px; }
        QFrame#setupRow { background: white; border-top: 1px solid #dfe2e6; }
        QFrame#drop[hover="true"], QTreeWidget[hover="true"] { background: #edf3fc; }

        QLabel { color: #252930; }
        QLabel#pageTitle { font-size: 19px; font-weight: 600; }
        QLabel#sectionTitle { font-size: 15px; font-weight: 600; }
        QLabel#dropTitle { color: #505965; font-size: 15px; }
        QLabel#hint, QLabel#path { color: #59616c; }
        QLabel#path { font-size: 12px; }
        QLabel#ready { color: #3e536f; }
        QLabel#warning { color: #98391f; }
        QLabel#step { color: #58606b; font-size: 15px; font-weight: 600; }

        QPushButton, QToolButton, QComboBox, QLineEdit, QSpinBox {
            background: #ffffff; color: #252930; border: 1px solid #bfc5cd;
            border-radius: 3px; padding: 5px 10px;
            selection-background-color: #234f87; selection-color: #ffffff;
        }
        QComboBox, QPushButton#languages { padding: 5px 26px 5px 8px; }
        QPushButton#languages { text-align: left; padding-left: 16px; min-height: 19px; }
        QPushButton#languages::menu-indicator {
            image: url("ASSETS/chevron.svg"); subcontrol-position: center right;
            subcontrol-origin: padding; right: 7px; width: 10px; height: 7px;
        }
        QFrame#inspector QComboBox, QPushButton#more { min-height: 18px; }
        QComboBox::drop-down { width: 25px; border: none; }
        QComboBox::down-arrow { image: url("ASSETS/chevron.svg"); width: 10px; height: 7px; }
        QLineEdit { placeholder-text-color: #626974; }
        QComboBox QLineEdit, QSpinBox QLineEdit { background: transparent; padding: 0; border: none; }
        QComboBox QAbstractItemView, QMenu {
            background: #ffffff; color: #252930; border: 1px solid #c5cbd3;
            selection-background-color: #e2ebf8; selection-color: #163961;
        }
        QMenu::item { padding: 5px 14px; }
        QMenu::item:selected { background: #e2ebf8; color: #163961; }
        QMenu#languageMenu::item { padding: 7px 26px; }
        QMenu#languageMenu::indicator { width: 14px; height: 14px; left: 10px; }
        QMenu#languageMenu::indicator:unchecked { border: 1px solid #aab2be; background: white; border-radius: 2px; }
        QMenu#languageMenu::indicator:unchecked:disabled { border-color: #d2d6db; background: #f4f5f7; }
        QMenu#languageMenu::indicator:checked { image: url("ASSETS/check.svg"); }
        QMenu::item:disabled:!checked { color: #69717d; }
        QMenu::separator { height: 1px; background: #dfe2e6; margin: 4px; }
        QSpinBox { min-width: 45px; padding: 5px 20px 5px 8px; qproperty-alignment: AlignCenter; }
        QSpinBox::up-button, QSpinBox::down-button {
            subcontrol-origin: padding; width: 20px; border: none;
        }
        /* The upper button adds the vertical stroke to the shared minus sign. */
        QSpinBox::up-button {
            padding: 4px 0; background-clip: content;
            background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0.44 transparent,
                stop:0.45 #474d55, stop:0.55 #474d55, stop:0.56 transparent);
        }
        QSpinBox::up-arrow, QSpinBox::down-arrow { background: #474d55; width: 8px; height: 2px; }
        QToolButton { padding-right: 26px; }
        QToolButton::menu-button { border: none; border-left: 1px solid #d4d7dc; width: 22px; }
        QToolButton::menu-arrow { image: url("ASSETS/chevron.svg"); width: 10px; height: 7px; }
        QWidget#queueTools QToolButton { background: transparent; border-color: transparent; padding: 5px 24px 5px 8px; }
        QWidget#queueTools QToolButton:disabled { color: #818996; }
        QWidget#queueTools QToolButton:enabled:hover { background: #e9ecf0; }
        QWidget#queueTools QToolButton:focus { border-color: #275b9d; }
        QFrame#toolbar QPushButton, QWidget#queueTools QPushButton, QFrame#statusbar QPushButton,
        QPushButton#quiet { background: transparent; border-color: transparent; padding: 5px 8px; }
        QFrame#statusbar QPushButton { padding: 1px 8px; }
        QPushButton:enabled:hover, QToolButton:enabled:hover, QPushButton:checked, QComboBox:enabled:hover {
            background: #f3f5f8; border-color: #9ba4b0;
        }
        QFrame#toolbar QPushButton:enabled:hover, QWidget#queueTools QPushButton:enabled:hover,
        QFrame#statusbar QPushButton:enabled:hover, QPushButton#quiet:enabled:hover {
            background: #e9ecf0; border-color: transparent;
        }
        QPushButton#start { padding: 8px 16px; font-weight: 600; }
        QPushButton#start:enabled { background: #1f4d85; border-color: #1f4d85; color: white; }
        QPushButton#start:enabled:hover { background: #183e70; border-color: #183e70; }
        QPushButton:disabled, QToolButton:disabled, QComboBox:disabled, QLineEdit:disabled,
        QSpinBox:disabled { color: #69717d; background: #eceef1; border-color: #dde0e5; }
        QFrame#toolbar QPushButton:disabled, QWidget#queueTools QPushButton:disabled {
            background: transparent; color: #818996; border-color: transparent;
        }
        QPushButton:focus, QToolButton:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus,
        QFrame#toolbar QPushButton:focus, QWidget#queueTools QPushButton:focus,
        QFrame#statusbar QPushButton:focus, QPushButton#quiet:focus { border-color: #275b9d; }
        QPushButton#start:focus:enabled { border-color: #0d2544; background: #173b69; }
        QTreeWidget {
            background: #ffffff; alternate-background-color: #fafbfc; color: #252930;
            border: none; selection-background-color: #dfeaf9; selection-color: #162d4a;
        }
        QTreeWidget::item { padding: 7px 4px; }
        QHeaderView::section {
            background: #f7f8f9; color: #444b55; padding: 7px;
            border: none; border-right: 1px solid #e0e3e7; border-bottom: 1px solid #dfe2e6;
        }
        QHeaderView::section:first { padding-left: 16px; }
        QProgressBar { background: #e1e5ea; color: #212934; border: none; text-align: center; }
        QProgressBar::chunk { background: #265995; }
        QWidget#window > QProgressBar, QFrame#statusbar QProgressBar,
        QFrame#inspector QProgressBar { min-height: 4px; max-height: 4px; }
        QProgressDialog QProgressBar::chunk { background: #a6c4e9; }
        QToolTip { color: white; background: #272c33; border: none; padding: 5px; }
    """.replace('ASSETS', Path(__file__).parent.as_posix())
