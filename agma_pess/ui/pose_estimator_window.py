"""Pose Estimator layout."""
from PyQt5 import QtWidgets

from .program_window import ProgramUi
from .widgets import label


class Pose_design_window(ProgramUi):
    def add_settings(self, layout):
        self.label_frames = label()
        self.comboBox_frames = QtWidgets.QComboBox()
        self.spinBox_fps = QtWidgets.QSpinBox()  # shown for "Other…"
        self.spinBox_fps.setMinimum(1)
        self.spinBox_fps.hide()
        self.checkBox_save = QtWidgets.QCheckBox()
        layout.addWidget(self.label_frames)
        layout.addWidget(self.comboBox_frames)
        layout.addWidget(self.spinBox_fps)
        layout.addSpacing(8)
        layout.addWidget(self.checkBox_save)
