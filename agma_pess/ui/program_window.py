"""Layout common to the Pose Estimator and the Sequence Selector."""
from PyQt5 import QtGui, QtWidgets

from .theme import theme
from .widgets import LanguageSwitch, LogoWidget, VideoView, button, card, label, logo_strip


class ProgramUi:
    """Video and progress on the left, settings on the right, logos at the bottom.

    Subclasses add their own settings, and what they need below the progress bar.
    """
    size = (1000, 660)          # the window opens at least this large, if the screen allows it
    minimum_size = (1000, 600)  # fits a 1920x1080 laptop at 150 % scaling
    screen_share = (0.6, 0.7)   # share of the screen the window takes when it opens
    view_size = (560, 200)

    def __init__(self, screen_height, screen_width):
        self.screen_height, self.screen_width = screen_height, screen_width

    def setupUi(self, window):
        theme()  # applies the stylesheet before the sizes are computed
        window.setWindowIcon(QtGui.QIcon('assets/images/vetruv_ico.ico'))
        window.setMinimumSize(*self.minimum_size)
        width = max(self.size[0], int(self.screen_width * self.screen_share[0]))
        height = max(self.size[1], int(self.screen_height * self.screen_share[1]))
        window.resize(width, min(height, self.screen_height - 40))  # 40: the title bar
        central = QtWidgets.QWidget(window)
        central.setObjectName('centralwidget')
        layout = QtWidgets.QVBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        content = QtWidgets.QHBoxLayout()
        content.setSpacing(12)
        content.addWidget(self.display_card(), 1)
        content.addWidget(self.settings_card())
        layout.addLayout(content, 1)
        layout.addWidget(logo_strip())
        window.setCentralWidget(central)

    # ------------------------------------------------------------------ left side
    def display_card(self):
        frame = card()
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        self.label_display_title = label('title')
        self.view = VideoView(*self.view_size)
        self.progressBar = QtWidgets.QProgressBar()
        self.progressBar.setTextVisible(False)  # the percentage is in label_status
        self.label_status = label('muted')
        self.label_status.setMinimumHeight(18)

        # Shown instead of the progress when the analysis is finished
        self.result = card('success')
        result_layout = QtWidgets.QHBoxLayout(self.result)
        result_layout.setContentsMargins(14, 8, 8, 8)
        self.label_result = label()
        self.pushButton_results = button(height=32)
        result_layout.addWidget(self.label_result, 1)
        result_layout.addWidget(self.pushButton_results)

        progress = QtWidgets.QWidget()
        progress_layout = QtWidgets.QVBoxLayout(progress)
        progress_layout.setContentsMargins(0, 6, 0, 0)
        progress_layout.setSpacing(6)
        progress_layout.addWidget(self.progressBar)
        progress_layout.addWidget(self.label_status)
        progress_layout.addStretch()
        self.progress_stack = QtWidgets.QStackedWidget()  # same height for both: nothing moves
        self.progress_stack.setFixedHeight(50)
        self.progress_stack.addWidget(progress)
        self.progress_stack.addWidget(self.result)

        layout.addWidget(self.label_display_title)
        layout.addWidget(self.view, 1)
        layout.addWidget(self.progress_stack)
        self.add_below_progress(layout)
        return frame

    def add_below_progress(self, layout):
        pass

    # ------------------------------------------------------------------ right side
    def settings_card(self):
        frame = card()
        frame.setFixedWidth(280)
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(8)
        header = QtWidgets.QHBoxLayout()
        self.label_settings_title = label('title')
        self.language_switch = LanguageSwitch()
        header.addWidget(self.label_settings_title)
        header.addStretch()
        header.addWidget(self.language_switch)

        self.pushButton_Load = button()
        self.label_video = label('muted', wrap=True)
        self.pushButton_Start = button('primary')
        self.pushButton_Stop = button()

        layout.addLayout(header)
        layout.addSpacing(4)
        layout.addWidget(self.pushButton_Load)
        layout.addWidget(self.label_video)
        layout.addSpacing(8)
        self.add_settings(layout)
        layout.addSpacing(10)
        layout.addWidget(self.pushButton_Start)
        layout.addWidget(self.pushButton_Stop)
        layout.addSpacing(12)
        self.logo = LogoWidget('assets/images/vetruv_png.png', 60, 60)  # fills the space left
        self.logo.setMaximumHeight(248)  # the width of the buttons
        bottom = QtWidgets.QVBoxLayout()
        bottom.addStretch(1)  # takes the height the logo cannot use, so the settings stay together
        bottom.addWidget(self.logo, 1000)
        layout.addLayout(bottom, 1)
        return frame

    def add_settings(self, layout):
        pass
