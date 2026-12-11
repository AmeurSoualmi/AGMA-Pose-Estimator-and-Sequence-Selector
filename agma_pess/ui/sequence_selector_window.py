"""Sequence Selector layout."""
import pyqtgraph
from PyQt5 import QtWidgets

from .program_window import ProgramUi
from .theme import theme
from .widgets import label


class Ui_MainWindow(ProgramUi):
    size = (1000, 750)
    screen_share = (0.65, 0.78)

    def add_below_progress(self, layout):
        self.graphWidget = pyqtgraph.PlotWidget()
        self.graphWidget.getPlotItem().hideAxis('left')
        self.graphWidget.getPlotItem().hideAxis('bottom')
        self.graphWidget.setFixedHeight(150)
        theme().changed.connect(self.color_graph)
        self.color_graph()
        layout.addWidget(self.graphWidget)

    def color_graph(self):
        self.graphWidget.setBackground(theme().colors['field'])

    def add_settings(self, layout):
        for name in ('number_seq', 'duration_seq'):
            title, field, error = label(), QtWidgets.QLineEdit(), label('error', wrap=True)
            error.hide()
            setattr(self, f'label_{name}', title)
            setattr(self, f'lineEdit_{name}', field)
            setattr(self, f'label_{name}_error', error)
            for widget in (title, field, error):
                layout.addWidget(widget)
            layout.addSpacing(6)
