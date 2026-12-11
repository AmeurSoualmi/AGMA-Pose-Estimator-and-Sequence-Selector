"""Widgets shared by the windows."""
import os

from PyQt5 import QtCore, QtGui, QtWidgets

from .theme import theme

VIDEO_EXTENSIONS = ('.webm', '.mkv', '.vob', '.avi', '.mts', '.mov', '.wmv', '.mp4', '.mpg', '.mpeg', '.3gp', '.flv')


def fitted(size, rect):
    """The largest rectangle with the proportions of `size`, centred in `rect`."""
    result = QtCore.QRect(QtCore.QPoint(0, 0), size.scaled(rect.size(), QtCore.Qt.KeepAspectRatio))
    result.moveCenter(rect.center())
    return result


def draw_pixmap(painter, pixmap, rect, ratio):
    """Draw a pixmap smoothly; ratio is the screen's pixel ratio (2 on Retina screens)."""
    scaled = pixmap.scaled(rect.size() * ratio, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
    painter.drawPixmap(rect, scaled)


def label(role=None, wrap=False):
    result = QtWidgets.QLabel()
    result.setWordWrap(wrap)
    if role:
        result.setProperty('role', role)
    return result


def button(role=None, height=38):
    result = QtWidgets.QPushButton()
    result.setMinimumHeight(height)
    if role:
        result.setProperty('role', role)
    return result


def card(role='card'):
    frame = QtWidgets.QFrame()
    frame.setProperty('role', role)
    return frame


class LogoWidget(QtWidgets.QWidget):
    """An image drawn as large as the widget allows, centred, always in its own proportions."""

    def __init__(self, image_path, width, height, fixed=False):
        super().__init__()
        self.pixmap = QtGui.QPixmap(image_path)
        if fixed:
            self.setFixedSize(width, height)
        else:
            self.setMinimumSize(width, height)
            self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

    def image_rect(self):
        """Where the image is drawn, in widget coordinates."""
        return fitted(self.pixmap.size(), self.rect())

    def paintEvent(self, event):
        if not self.pixmap.isNull():
            draw_pixmap(QtGui.QPainter(self), self.pixmap, self.image_rect(), self.devicePixelRatioF())


def logo_strip():
    """The logos of the institutions, on white in both themes: some of them have black text."""
    frame = card('logos')
    layout = QtWidgets.QHBoxLayout(frame)
    layout.setContentsMargins(24, 8, 24, 8)
    for i, (name, width) in enumerate((('UJM', 100), ('chu', 110), ('sainbiose', 110), ('HubertCurien', 146))):
        if i:
            layout.addStretch()
        layout.addWidget(LogoWidget(f'assets/images/{name}.png', width, 40, fixed=True))
    return frame


class LanguageSwitch(QtWidgets.QWidget):
    """EN | FR, with the current language in bold."""
    chosen = QtCore.pyqtSignal(str)

    def __init__(self):
        super().__init__()
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.buttons = {}
        group = QtWidgets.QButtonGroup(self)
        for code, name in (('en', 'English'), ('fr', 'Français')):
            if self.buttons:
                bar = label('muted')
                bar.setText('|')
                layout.addWidget(bar)
            choice = QtWidgets.QPushButton(code.upper())
            choice.setProperty('role', 'language')
            choice.setCheckable(True)
            choice.setToolTip(name)
            choice.setAccessibleName(name)
            choice.setCursor(QtCore.Qt.PointingHandCursor)
            choice.clicked.connect(lambda checked=False, code=code: self.chosen.emit(code))
            group.addButton(choice)
            layout.addWidget(choice)
            self.buttons[code] = choice

    def set_language(self, code):
        self.buttons[code].setChecked(True)


class ChoiceButton(QtWidgets.QPushButton):
    """A large button with a title and a line that says what it does."""

    def __init__(self):
        super().__init__()
        self.setProperty('role', 'choice')
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.title, self.about = label('title'), label('muted', wrap=True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(16, 11, 16, 11)
        layout.setSpacing(3)
        for part in (self.title, self.about):
            part.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            layout.addWidget(part)
        policy = QtWidgets.QSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.setSizePolicy(policy)

    def set_texts(self, title, about):
        self.title.setText(title)
        self.about.setText(about)
        self.setAccessibleName(title)
        self.setAccessibleDescription(about)
        self.fit_height()

    def fit_height(self):
        height = self.layout().totalHeightForWidth(self.width())
        if height > 0 and height != self.minimumHeight():
            self.setFixedHeight(height)
        self.layout().invalidate()  # or the labels keep the positions of the previous text
        self.layout().activate()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_height()


class VideoView(QtWidgets.QWidget):
    """Shows video frames; videos can be dropped on it, and it can be clicked while it is empty."""
    clicked = QtCore.pyqtSignal()
    dropped = QtCore.pyqtSignal(list)

    def __init__(self, width, height):
        super().__init__()
        self.setMinimumSize(width, height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.setAcceptDrops(True)
        self.setFocusPolicy(QtCore.Qt.TabFocus)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.pixmap = None
        self.hint = self.error = ''
        self.highlighted = self.locked = False
        theme().changed.connect(self.update)

    def set_hint(self, hint):
        self.hint = hint
        self.setAccessibleName(hint.replace('\n', ' '))
        self.update()

    def set_image(self, image):
        """Show a QImage."""
        self.pixmap, self.error = QtGui.QPixmap.fromImage(image), ''
        self.unsetCursor()
        self.update()

    def set_error(self, message):
        self.pixmap, self.error = None, message
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.update()

    def set_locked(self, locked):
        """While locked (a video is being analysed), clicks and drops are ignored."""
        self.locked = locked

    def paintEvent(self, event):
        colors = theme().colors
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        area = QtCore.QRectF(self.rect()).adjusted(1, 1, -1, -1)
        active = self.highlighted or (self.pixmap is None and self.hasFocus())
        pen = QtGui.QPen(QtGui.QColor(colors['accent' if active else 'border']), 2 if active else 1.5)
        if self.pixmap is None:
            pen.setStyle(QtCore.Qt.DashLine)
        painter.setBrush(QtGui.QColor(colors['accent_soft' if self.highlighted else 'field']))
        painter.setPen(pen)
        painter.drawRoundedRect(area, 8, 8)
        if self.pixmap is not None:
            inside = self.rect().adjusted(4, 4, -4, -4)
            draw_pixmap(painter, self.pixmap, fitted(self.pixmap.size(), inside), self.devicePixelRatioF())
            return
        font = painter.font()
        font.setPixelSize(16)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(colors['muted']))
        hint = f'{self.error}\n\n{self.hint}' if self.error else self.hint
        painter.drawText(self.rect().adjusted(20, 20, -20, -20),
                         QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, hint)

    def mouseReleaseEvent(self, event):
        if (event.button() == QtCore.Qt.LeftButton and self.pixmap is None and not self.locked
                and self.rect().contains(event.pos())):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_Space, QtCore.Qt.Key_Return) and self.pixmap is None and not self.locked:
            self.clicked.emit()
        else:
            super().keyPressEvent(event)

    @staticmethod
    def videos(event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        return [p for p in paths if os.path.splitext(p)[1].lower() in VIDEO_EXTENSIONS]

    def set_highlighted(self, highlighted):
        self.highlighted = highlighted
        self.update()

    def dragEnterEvent(self, event):
        if not self.locked and self.videos(event):
            event.acceptProposedAction()
            self.set_highlighted(True)

    def dragLeaveEvent(self, event):
        self.set_highlighted(False)

    def dropEvent(self, event):
        self.set_highlighted(False)
        paths = self.videos(event)
        if paths and not self.locked:
            event.acceptProposedAction()
            self.dropped.emit(paths)
