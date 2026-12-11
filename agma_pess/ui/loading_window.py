"""Start window layout: loads the models, then offers the two programs."""
from PyQt5 import QtCore, QtGui, QtWidgets

from .theme import theme
from .widgets import ChoiceButton, LanguageSwitch, LogoWidget, card, label


class Ui_loading_window:
    def __init__(self, screen_height, screen_width):
        self.screen_height, self.screen_width = screen_height, screen_width

    def setupUi(self, window):
        theme()  # applies the stylesheet before the sizes are computed
        window.setWindowTitle('AGMA-PESS')
        window.setWindowIcon(QtGui.QIcon('assets/images/vetruv_ico.ico'))
        window.setMinimumSize(440, 560)
        window.resize(max(460, int(self.screen_width * 0.25)), max(600, int(self.screen_height * 0.62)))
        central = QtWidgets.QWidget(window)
        central.setObjectName('centralwidget')
        outer = QtWidgets.QVBoxLayout(central)
        outer.setContentsMargins(14, 14, 14, 14)
        frame = card()
        outer.addWidget(frame)
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(20, 14, 20, 20)
        layout.setSpacing(14)

        header = QtWidgets.QHBoxLayout()
        self.label_title = label('title')
        self.language_switch = LanguageSwitch()
        header.addWidget(self.label_title)
        header.addStretch()
        header.addWidget(self.language_switch)

        self.label_vettruve = LogoWidget('assets/images/vetruv_png.png', 160, 160)

        # Two pages of the same height, so nothing moves when the models are loaded
        loading = QtWidgets.QWidget()
        loading_layout = QtWidgets.QVBoxLayout(loading)
        loading_layout.setContentsMargins(0, 0, 0, 0)
        loading_layout.setSpacing(10)
        self.label_loading = label(wrap=True)
        self.label_loading.setAlignment(QtCore.Qt.AlignCenter)
        self.progressBar = QtWidgets.QProgressBar()
        self.progressBar.setTextVisible(False)
        loading_layout.addStretch()
        loading_layout.addWidget(self.label_loading)
        loading_layout.addWidget(self.progressBar)
        loading_layout.addStretch()

        choices = QtWidgets.QWidget()
        choices_layout = QtWidgets.QVBoxLayout(choices)
        choices_layout.setContentsMargins(0, 0, 0, 0)
        choices_layout.setSpacing(10)
        self.button_pose = ChoiceButton()
        self.button_sequence = ChoiceButton()
        choices_layout.addWidget(self.button_pose)
        choices_layout.addWidget(self.button_sequence)

        self.pages = QtWidgets.QStackedWidget()
        self.pages.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Maximum)
        self.pages.addWidget(loading)
        self.pages.addWidget(choices)

        layout.addLayout(header)
        layout.addWidget(self.label_vettruve, 1)
        layout.addWidget(self.pages)
        window.setCentralWidget(central)
