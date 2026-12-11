"""Colours and stylesheet of the app, in light and dark (follows the system where Qt reports it)."""
from PyQt5 import QtCore, QtGui

LIGHT = {
    'window': '#f3f4f6', 'card': '#ffffff', 'border': '#d9dce1', 'field': '#f8f9fb',
    'text': '#1c1f24', 'muted': '#626a76', 'button': '#ffffff', 'button_hover': '#eef1f5',
    'accent': '#2563eb', 'accent_hover': '#1d4fd0', 'accent_soft': '#eaf1ff', 'error': '#c62828',
    'disabled': '#a3a9b3', 'disabled_fill': '#e6e8ec', 'success_fill': '#e7f6ec', 'success_border': '#a9dbb9',
}
DARK = {
    'window': '#1b1c1f', 'card': '#26282c', 'border': '#3c3f45', 'field': '#1f2124',
    'text': '#eceef1', 'muted': '#a2a9b4', 'button': '#34373d', 'button_hover': '#3f434a',
    'accent': '#2f6fed', 'accent_hover': '#4a83f3', 'accent_soft': '#26324a', 'error': '#ff8a80',
    'disabled': '#747b86', 'disabled_fill': '#2f3237', 'success_fill': '#1f3527', 'success_border': '#34603f',
}

STYLE = """
QWidget {{ font-size: 14px; }}
QWidget#centralwidget {{ background: {window}; }}
QFrame[role="card"] {{ background: {card}; border: 1px solid {border}; border-radius: 10px; }}
QFrame[role="logos"] {{ background: #ffffff; border: 1px solid {border}; border-radius: 10px; }}
QFrame[role="success"] {{ background: {success_fill}; border: 1px solid {success_border}; border-radius: 8px; }}
QLabel {{ color: {text}; }}
QLabel[role="title"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {muted}; }}
QLabel[role="error"] {{ color: {error}; }}

QPushButton {{ background: {button}; color: {text}; border: 1px solid {border}; border-radius: 7px;
               padding: 7px 14px; }}
QPushButton:hover {{ background: {button_hover}; }}
QPushButton:focus {{ border-color: {accent}; }}
QPushButton:disabled {{ background: {disabled_fill}; color: {disabled}; border-color: {disabled_fill}; }}
QPushButton[role="primary"] {{ background: {accent}; color: #ffffff; border-color: {accent}; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: {accent_hover}; }}
QPushButton[role="primary"]:focus {{ border-color: {text}; }}
QPushButton[role="primary"]:disabled {{ background: {disabled_fill}; color: {disabled};
                                        border-color: {disabled_fill}; }}
QPushButton[role="choice"] {{ border-radius: 10px; padding: 0; }}
QPushButton[role="choice"]:hover {{ background: {accent_soft}; border-color: {accent}; }}
QPushButton[role="language"] {{ background: transparent; border: none; padding: 2px 4px; color: {muted}; }}
QPushButton[role="language"]:hover, QPushButton[role="language"]:focus {{ color: {accent}; }}
QPushButton[role="language"]:checked {{ color: {text}; font-weight: 700; }}

QLineEdit, QSpinBox, QComboBox {{ background: {field}; color: {text}; border: 1px solid {border};
                                  border-radius: 6px; padding: 5px 8px; min-height: 18px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {accent}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {disabled}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url(assets/images/chevron.png); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {card}; color: {text}; border: 1px solid {border};
                               selection-background-color: {accent}; selection-color: #ffffff; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
QCheckBox {{ color: {text}; spacing: 8px; }}
QCheckBox:disabled {{ color: {disabled}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {muted}; border-radius: 4px;
                        background: {field}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent};
                                image: url(assets/images/check.png); }}
QCheckBox::indicator:focus {{ border-color: {accent}; }}

QProgressBar {{ background: {disabled_fill}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
"""


class Theme(QtCore.QObject):
    """Applies the stylesheet to the app, and again when the system switches between light and dark."""
    changed = QtCore.pyqtSignal()

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.colors = None
        self.update()
        app.paletteChanged.connect(lambda _palette: self.update())

    def update(self):
        dark = self.app.palette().color(QtGui.QPalette.Window).lightness() < 128
        colors = DARK if dark else LIGHT
        if colors is not self.colors:
            self.colors = colors
            self.app.setStyleSheet(STYLE.format(**colors))
            self.changed.emit()


_theme = None


def theme():
    """The app's Theme, created the first time (a QApplication must exist)."""
    global _theme
    if _theme is None:
        _theme = Theme(QtCore.QCoreApplication.instance())
    return _theme
