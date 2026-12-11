"""AGMA-PESS: infant Pose Estimator and Sequence Selector for General Movement Assessment.

Runs the detection and pose models with ONNX Runtime (see pose_engine.py); no PyTorch needed.
Performance and analysis options are in config/settings.json.
"""
import json
import os
import sys
import time


def app_dir():
    """Folder of the application's files (models, assets, config): the project folder, or,
    when packaged with PyInstaller, the folder it unpacked them to (next to the .exe on
    Windows, inside AGMA-PESS.app on macOS)."""
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def video_dialog_folder():
    """Folder the video dialogs open in: the home folder in the macOS app (its own folder
    is inside the app bundle), the application folder otherwise."""
    if getattr(sys, 'frozen', False) and sys.platform == 'darwin':
        return os.path.expanduser('~')
    return '.'


# Every relative path (models, assets, config) is relative to the application folder,
# whatever folder the app is started from.
os.chdir(app_dir())

# ONNX Runtime must be loaded before PyQt5: on Windows, PyQt5 ships an older Visual C++
# runtime DLL, and loading it first makes ONNX Runtime fail with "DLL load failed".
from .pose_engine import PoseEngine

import cv2
import numpy as np
import pandas as pd

from .hrnet.config import cfg
from .ui.sequence_selector_window import Ui_MainWindow
from .ui.pose_estimator_window import Pose_design_window
from .ui.loading_window import Ui_loading_window
from .ui.help_menu import add_help_menu
from .ui.texts import duration, text, time_left
from .ui.widgets import VIDEO_EXTENSIONS
from .drawing import dataframe_columns, draw_pose
from .sequence_analysis import MovementTracker, smooth, select_sequences
from .video_tools import find_ffmpeg, cut_sequence

import pyqtgraph
from PyQt5 import QtGui, QtWidgets
from PyQt5.QtCore import Qt, QTranslator, QThread, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QImage
from PyQt5.QtWidgets import QApplication, QFileDialog, QMainWindow


# ------------------------------------------------------------------------------
# Settings (config/settings.json; see the README for what each one does)
# ------------------------------------------------------------------------------
DEFAULT_SETTINGS = {
    "device": "auto",                     # auto (GPU if found, else CPU) | cpu
    "detection_threshold": 0.4,           # person score needed (RTMDet scores are lower than Faster R-CNN's)
    "detection_overlap": 0.4,             # boxes overlapping more than this are the same person
    "batch_size": 4,
    "ui_refresh_seconds": 0.05,
    "movement_min_confidence": 0.2,
    "movement_min_visible_joints": 6,
    "movement_smoothing_seconds": 3,
    "exact_cuts": True,
}


def load_settings(path='config/settings.json'):
    settings = dict(DEFAULT_SETTINGS)
    try:
        with open(path, encoding='utf-8') as f:
            settings.update(json.load(f))
    except FileNotFoundError:
        pass
    return settings


SETTINGS = load_settings()
engine = None  # PoseEngine, created by ModelLoader


def video_stem(path):
    """Video path without its extension (works for .mp4 as well as .webm or .mpeg)."""
    return os.path.splitext(path)[0]


def save_image(path, image):
    """Write a JPEG. cv2.imwrite fails silently on Windows when the path has accents."""
    ok, data = cv2.imencode('.jpg', image)
    if not ok:
        raise RuntimeError(f'could not save {path}')
    data.tofile(path)


def open_folder(path):
    QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(path)))


class ModelLoader(QThread):
    """Background thread for loading heavy ML models, this class was added in the second version of AGMA-PESS after feedback from users"""
    # Signals to communicate with main thread
    progress_updated = pyqtSignal(int, str)  # progress percentage, key of the message in ui/texts.py
    models_loaded = pyqtSignal(object)       # PoseEngine
    error_occurred = pyqtSignal(str)         # error message

    def run(self):
        """Execute model loading in background thread"""
        try:
            self.progress_updated.emit(20, 'load_config')
            cfg.defrost()
            cfg.merge_from_file('config/inference-config.yaml')
            cfg.freeze()

            self.progress_updated.emit(40, 'load_models')
            loaded = PoseEngine(
                models_dir='models',
                device=SETTINGS['device'],
                threshold=SETTINGS['detection_threshold'],
                overlap=SETTINGS['detection_overlap'],
                batch_size=SETTINGS['batch_size'])
            self.progress_updated.emit(100, 'load_done')
            self.models_loaded.emit(loaded)

        except Exception as e:
            self.error_occurred.emit(f"Error loading models: {str(e)}")


class InferenceWorker(QThread):
    """Base class for the background threads that run the models on video frames.

    Frames are read sequentially (no seeking) and sent to the models in batches,
    so the window stays responsive while a video is processed.
    """
    progress = pyqtSignal(int)        # last frame index processed
    preview = pyqtSignal(object)      # BGR frame to display
    failed = pyqtSignal(str)          # error message

    def __init__(self):
        super().__init__()
        self._stop_requested = False
        self._last_refresh = 0.0
        self.batch_size = engine.batch_size

    def request_stop(self):
        self._stop_requested = True

    def stopped(self):
        return self._stop_requested

    def time_to_refresh(self):
        """True at most once every ui_refresh_seconds."""
        now = time.monotonic()
        if now - self._last_refresh >= SETTINGS['ui_refresh_seconds']:
            self._last_refresh = now
            return True
        return False

    def frame_batches(self, video, length, step):
        """Yield lists of (frame_index, frame) for every `step`-th frame below `length`.

        Skipped frames are only grabbed, not converted, which is much cheaper than
        seeking with CAP_PROP_POS_FRAMES for each frame.
        """
        batch = []
        for index in range(length):
            if self._stop_requested:
                return
            if not video.grab():
                break
            if index % step:
                continue
            ret, frame = video.retrieve()
            if not ret:
                continue
            batch.append((index, frame))
            if len(batch) == self.batch_size:
                yield batch
                batch = []
        if batch and not self._stop_requested:
            yield batch

    def estimate(self, batch):
        """PoseResults for a batch of (frame_index, frame)."""
        return engine.estimate([frame for _, frame in batch])


class SequenceWorker(InferenceWorker):
    """Builds the movement signal of a video, sampling one frame per second."""
    movements = pyqtSignal(object, object)   # movement signal so far, flagged indexes
    done = pyqtSignal(object, object)        # final signal and flagged indexes, or None, None

    def __init__(self, video_path, video_fps, video_length):
        super().__init__()  # one frame per second: always run the detector
        self.video_path = video_path
        self.video_fps = video_fps
        self.video_length = video_length

    def run(self):
        signal, flagged = None, None
        try:
            signal, flagged = self.compute_movements()
        except Exception as e:
            self.failed.emit(str(e))
            signal, flagged = None, None
        if self.stopped():
            signal, flagged = None, None
        self.done.emit(signal, flagged)

    def compute_movements(self):
        video = cv2.VideoCapture(self.video_path)
        try:
            tracker = MovementTracker(SETTINGS['movement_min_confidence'], SETTINGS['movement_min_visible_joints'])
            step = max(1, self.video_fps)
            # Frames 0, fps, 2*fps, ... up to and including video_length.
            for batch in self.frame_batches(video, self.video_length + 1, step):
                for result in self.estimate(batch):
                    tracker.add(result)
                last_index, last_frame = batch[-1]
                self.progress.emit(last_index)
                if self.time_to_refresh():
                    self.preview.emit(last_frame)
                    self.movements.emit(list(tracker.signal), list(tracker.flagged))
            self.movements.emit(list(tracker.signal), list(tracker.flagged))
            return tracker.signal, tracker.flagged
        finally:
            video.release()


class CutWorker(QThread):
    """Cuts the selected sequences with ffmpeg in the background."""
    failed = pyqtSignal(str)
    done = pyqtSignal()

    def __init__(self, video_path, starts, duration, output_dir):
        super().__init__()
        self.video_path, self.starts, self.duration, self.output_dir = video_path, starts, duration, output_dir

    def run(self):
        try:
            ffmpeg = find_ffmpeg()
            if ffmpeg is None:
                raise RuntimeError('ffmpeg was not found. Install it (for example "pip install imageio-ffmpeg") '
                                   'or set the AGMA_FFMPEG environment variable to its path.')
            os.makedirs(self.output_dir, exist_ok=True)
            for cntr, start in enumerate(self.starts, 1):
                cut_sequence(ffmpeg, self.video_path, start, self.duration,
                             os.path.join(self.output_dir, f'sequence_{cntr}.mp4'),
                             reencode=SETTINGS['exact_cuts'])
        except Exception as e:
            self.failed.emit(str(e))
        self.done.emit()


class PoseWorker(InferenceWorker):
    """Estimates the pose on the selected frames of each video and saves them to Excel."""
    video_started = pyqtSignal(int, int, int)  # video index, number of videos, frame count
    fps_checked = pyqtSignal(bool)             # whether the FPS is valid for this video
    done = pyqtSignal()

    def __init__(self, videos_paths, number_fps, save_images, output_root):
        super().__init__()
        self.videos_paths = videos_paths
        self.number_fps = number_fps
        self.save_images = save_images
        self.output_dir = os.path.join(output_root, "Pose_estimations")

    def run(self):
        try:
            for idx, video_path in enumerate(self.videos_paths):
                if self.stopped():
                    break
                self.process_video(idx, video_path)
        except Exception as e:
            self.failed.emit(str(e))
        self.done.emit()

    def process_video(self, idx, video_path):
        video = cv2.VideoCapture(video_path)
        try:
            video_fps = int(video.get(cv2.CAP_PROP_FPS))
            video_length = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
            self.video_started.emit(idx, len(self.videos_paths), video_length)

            if self.number_fps < 0 or self.number_fps > video_fps:
                self.fps_checked.emit(False)
                return
            self.fps_checked.emit(True)

            # 0 FPS means every frame; otherwise keep one frame every video_fps // number_fps.
            step = 1 if self.number_fps == 0 else video_fps // self.number_fps
            name = os.path.basename(video_stem(video_path))
            images_dir = os.path.join(self.output_dir, name + "_images")
            if self.save_images:
                os.makedirs(images_dir, exist_ok=True)

            rows = []
            frames_read = 0  # image names count read frames when sampling, frame indexes otherwise
            for batch in self.frame_batches(video, video_length, step):
                for (index, frame), result in zip(batch, self.estimate(batch)):
                    image_number = index if step == 1 else frames_read
                    frames_read += 1
                    if result.keypoints is None:
                        continue
                    draw_pose(result.keypoints, frame)
                    rows.append([[round(kp[0]), round(kp[1]), round(conf[0], 2)]
                                 for kp, conf in zip(result.keypoints.tolist(), result.scores.tolist())])
                    if self.save_images:
                        save_image(os.path.join(images_dir, str(image_number) + ".jpg"), frame)
                    if self.time_to_refresh():
                        self.preview.emit(frame)
                self.progress.emit(batch[-1][0] + 1)

            self.progress.emit(video_length)
            self.save_detections(name, rows)
        finally:
            video.release()

    def save_detections(self, name, rows):
        """Save the keypoints of every frame with a detected infant to an Excel file."""
        os.makedirs(self.output_dir, exist_ok=True)
        detections = pd.DataFrame(rows, columns=dataframe_columns)
        detections.to_excel(os.path.join(self.output_dir, f"{name}.xlsx"), index=True)


def set_label(widget, message):
    """Show an error label only while it has something to say."""
    widget.setText(message)
    widget.setVisible(bool(message))


class AppWindow(QMainWindow):
    """What the three windows share: the language and the Help menu."""

    def setup_language(self):
        self.help_menu = add_help_menu(self, language)
        self.ui.language_switch.chosen.connect(self.set_language)
        self.ui.language_switch.set_language(language)

    def set_language(self, code):
        global language
        language = code
        if code == 'fr':
            translator.load("assets/translations/french.qm")
            app.installTranslator(translator)
        else:
            app.removeTranslator(translator)
        self.ui.language_switch.set_language(code)
        self.retranslateUi()

    def retranslateUi(self):
        self.help_menu.set_language(language)


class First_window(AppWindow):
    """Loads the models, then lets the user choose one of the two programs."""

    def __init__(self, Screen_height, Screen_width):
        super().__init__()
        self.closed_manually = True
        self.loading_message = 'load_models'
        self.ui = Ui_loading_window(Screen_height, Screen_width)
        self.ui.setupUi(self)
        self.setup_language()
        self.retranslateUi()
        self.ui.button_pose.clicked.connect(lambda: self.start('pose_estimator'))
        self.ui.button_sequence.clicked.connect(lambda: self.start('sequence_selector'))

        self.model_loader = ModelLoader()
        self.model_loader.progress_updated.connect(self.update_loading_progress)
        self.model_loader.models_loaded.connect(self.on_models_loaded)
        self.model_loader.error_occurred.connect(self.on_loading_error)
        self.start_model_loading()

    def start_model_loading(self):
        """Load the models in the background."""
        self.model_loader.start()

    def update_loading_progress(self, progress, message):
        self.loading_message = message
        self.ui.progressBar.setValue(progress)
        self.ui.label_loading.setText(text(language, message))

    def on_models_loaded(self, loaded_engine):
        global engine
        engine = loaded_engine
        self.show_programs()

    def show_programs(self):
        self.ui.pages.setCurrentIndex(1)

    def on_loading_error(self, error_message):
        self.ui.progressBar.hide()
        self.update_loading_progress(0, 'load_error')
        QtWidgets.QMessageBox.critical(self, "AGMA-PESS", error_message)

    def retranslateUi(self):
        super().retranslateUi()
        self.ui.label_title.setText(self.tr("AGMA Pose Estimator && Sequence Selector").replace('&&', '&'))
        self.ui.label_loading.setText(text(language, self.loading_message))
        self.ui.button_pose.set_texts(text(language, 'pose_title'), text(language, 'pose_about'))
        self.ui.button_sequence.set_texts(text(language, 'sequence_title'), text(language, 'sequence_about'))

    def start(self, chosen):
        """Close this window; main() then opens the chosen program."""
        global program
        program = chosen
        self.closed_manually = False
        self.close()

    def closeEvent(self, event):
        """Ensure background thread is properly terminated"""
        if self.model_loader.isRunning():
            self.model_loader.quit()
            self.model_loader.wait()
        super().closeEvent(event)


class ProgramWindow(AppWindow):
    """What the Pose Estimator and the Sequence Selector share: choosing videos, the progress
    and the result of an analysis."""
    several_videos = False

    def setup(self):
        self.worker = None
        self.video_length = 0
        self.error = False        # the current analysis failed
        self.status = None        # functions returning the texts, called again when the language changes
        self.result = None
        self.started_at = 0.0
        self.ui.setupUi(self)
        self.setup_language()
        self.ui.view.clicked.connect(self.open)
        self.ui.view.dropped.connect(self.load_videos)
        self.ui.pushButton_Load.clicked.connect(self.open)
        self.ui.pushButton_Start.clicked.connect(self.run)
        self.ui.pushButton_Stop.clicked.connect(self.stop)
        self.ui.pushButton_results.clicked.connect(self.open_results)
        self.ui.pushButton_Start.setEnabled(False)  # until a video is chosen
        self.ui.pushButton_Stop.setEnabled(False)
        self.retranslateUi()

    def retranslateUi(self):
        super().retranslateUi()
        self.ui.label_display_title.setText(self.tr("Display"))
        self.ui.label_settings_title.setText(self.tr("Settings"))
        self.ui.pushButton_Load.setText(self.tr("Load Video"))
        self.ui.pushButton_Start.setText(self.tr("Start"))
        self.ui.pushButton_Stop.setText(self.tr("Stop"))
        self.ui.pushButton_results.setText(text(language, 'open_results'))
        self.ui.view.set_hint(text(language, 'drop_many' if self.several_videos else 'drop_one'))
        self.ui.label_video.setText(self.video_description())
        self.show_texts()

    # ------------------------------------------------------------------ videos
    def open(self):
        """Choose the video(s) in a dialog."""
        choose = QFileDialog.getOpenFileNames if self.several_videos else QFileDialog.getOpenFileName
        title = self.tr('Select your videos') if self.several_videos else self.tr('Select your video')
        patterns = ' '.join(f'*{e} *{e.upper()}' for e in VIDEO_EXTENSIONS)
        chosen = choose(self, title, video_dialog_folder(), f"{text(language, 'video_files')} ({patterns})")[0]
        if chosen:
            self.load_videos(chosen if self.several_videos else [chosen])

    def load_videos(self, paths):
        """Use these videos, if the first frame of each one can be read."""
        paths = paths if self.several_videos else paths[:1]
        infos, first_frame = [], None
        for path in paths:
            video = cv2.VideoCapture(path)
            ok, frame = video.read()
            infos.append((int(video.get(cv2.CAP_PROP_FRAME_COUNT)), int(video.get(cv2.CAP_PROP_FPS))))
            video.release()
            if not ok:
                self.clear_videos()
                self.ui.view.set_error(text(language, 'unreadable', name=os.path.basename(path)))
                return
            first_frame = frame if first_frame is None else first_frame
        self.use_videos(paths, infos)
        self.show_frame(first_frame)
        self.ui.label_video.setText(self.video_description())
        self.ui.pushButton_Start.setEnabled(True)
        self.ui.progressBar.setValue(0)
        self.set_texts()

    def clear_videos(self):
        self.use_videos([], [])
        self.ui.label_video.setText(self.video_description())
        self.ui.pushButton_Start.setEnabled(False)
        self.ui.progressBar.setValue(0)
        self.set_texts()

    def show_frame(self, frame):
        """Show a BGR frame."""
        image = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self.ui.view.set_image(QImage(image.data, image.shape[1], image.shape[0], image.strides[0],
                                      QImage.Format_RGB888))

    # ------------------------------------------------------------------ analysis
    def set_running(self, running):
        """Lock the controls while videos are being processed."""
        self.ui.pushButton_Load.setEnabled(not running)
        self.ui.pushButton_Start.setEnabled(not running)
        self.ui.pushButton_Stop.setEnabled(running)
        self.ui.view.set_locked(running)

    def begin(self, worker):
        """Start a worker, showing its progress."""
        self.worker = worker
        self.error = False
        self.started_at = time.monotonic()
        self.set_running(True)
        self.ui.progressBar.setMaximum(max(1, self.video_length))
        self.reset_progress()
        worker.progress.connect(self.on_progress)
        worker.preview.connect(self.show_frame)
        worker.failed.connect(self.on_worker_failed)
        worker.start()

    def reset_progress(self):
        self.first_progress = None  # (time, frame) the time left is estimated from
        self.ui.progressBar.setValue(0)
        self.set_texts(status=lambda: self.prefix() + text(language, 'starting'))

    def prefix(self):
        """What comes before the percentage in the status."""
        return ''

    def on_progress(self, frame):
        self.ui.progressBar.setValue(frame)
        if self.worker.stopped():
            return
        now = time.monotonic()
        if self.first_progress is None:
            self.first_progress = (now, frame)
        start, first_frame = self.first_progress
        parts = [f'{100 * min(frame, self.video_length) // max(1, self.video_length)} %']
        left = None
        if now - start > 2 and frame > first_frame:  # before that, the estimate is not reliable
            left = (self.video_length - frame) * (now - start) / (frame - first_frame)
        self.set_texts(status=lambda: self.prefix() + ' · '.join(
            parts + ([time_left(language, left)] if left is not None else [])))

    def stop(self):
        if self.worker is not None:
            self.worker.request_stop()
            self.ui.pushButton_Stop.setEnabled(False)
            self.set_texts(status=lambda: text(language, 'stop_hint'))

    def on_worker_failed(self, message):
        self.error = True
        QtWidgets.QMessageBox.critical(self, "AGMA-PESS", message)

    def finish(self, result=None, status=None):
        """End of an analysis: a result with the Open results button, or only a status."""
        self.set_running(False)
        if self.error:
            result, status = None, lambda: text(language, 'failed')
        self.set_texts(status=status, result=result)

    def finished_text(self):
        elapsed = duration(time.monotonic() - self.started_at)
        return lambda: text(language, 'finished', time=elapsed)

    def set_texts(self, status=None, result=None):
        self.status, self.result = status, result
        self.show_texts()

    def show_texts(self):
        self.ui.label_status.setText(self.status() if self.status else '')
        self.ui.label_result.setText(self.result() if self.result else '')
        self.ui.progress_stack.setCurrentIndex(1 if self.result else 0)

    def running_workers(self):
        return [w for w in (self.worker,) if w is not None and w.isRunning()]

    def closeEvent(self, event):
        for worker in self.running_workers():
            if hasattr(worker, 'request_stop'):
                worker.request_stop()
            worker.wait()
        super().closeEvent(event)


class Sequence_selector(ProgramWindow):
    def __init__(self, Screen_height, Screen_width):
        super().__init__()
        self.video_path = ''
        self.video_fps = 0
        self.cut_worker = None
        self.curve = None
        self.flag_points = None
        self.ui = Ui_MainWindow(Screen_height, Screen_width)
        self.setup()

    def retranslateUi(self):
        super().retranslateUi()
        self.setWindowTitle(f"AGMA {text(language, 'sequence_title')}")
        self.ui.label_number_seq.setText(self.tr("Number of sequences:"))
        self.ui.label_duration_seq.setText(self.tr("Sequences duration (minutes):"))
        self.ui.lineEdit_number_seq.setPlaceholderText(text(language, 'example', value='3'))
        self.ui.lineEdit_duration_seq.setPlaceholderText(text(language, 'example', value='1'))

    def use_videos(self, paths, infos):
        self.video_path = paths[0] if paths else ''
        self.video_length, self.video_fps = infos[0] if infos else (0, 0)
        self.clear_graph()

    def video_description(self):
        if not self.video_path:
            return ''
        return f'{os.path.basename(self.video_path)}\n{duration(self.video_length / max(self.video_fps, 1))}'

    def results_folder(self):
        return video_stem(self.video_path) + "_Sequences"

    def open_results(self):
        open_folder(self.results_folder())

    def set_running(self, running):
        super().set_running(running)
        self.ui.lineEdit_number_seq.setEnabled(not running)
        self.ui.lineEdit_duration_seq.setEnabled(not running)

    def run(self):
        """Compute the movement signal of the video in a background thread."""
        if not self.validate_inputs():
            return
        self.clear_graph()
        self.curve = self.ui.graphWidget.plot([], [], pen=pyqtgraph.mkPen('#4a8fe0', width=2))
        self.flag_points = self.ui.graphWidget.plot([], [], pen=None, symbol='o', symbolSize=6,
                                                    symbolBrush='r', symbolPen=None)
        worker = SequenceWorker(self.video_path, self.video_fps, self.video_length)
        worker.movements.connect(self.update_graph)
        worker.done.connect(self.on_movements_ready)
        self.begin(worker)

    def validate_inputs(self):
        """Read the number of sequences and their duration; False (and an error shown) if they are wrong."""
        number_error = duration_error = ''
        try:
            self.number_sequences = int(self.ui.lineEdit_number_seq.text())
            if self.number_sequences <= 0:
                raise ValueError
        except ValueError:
            number_error = self.tr("Please choose a valid number!")
        try:
            self.duration = int(float(self.ui.lineEdit_duration_seq.text().replace(',', '.')) * 60)
            if self.duration <= 0:
                raise ValueError
            if not number_error and self.number_sequences * self.duration * self.video_fps > self.video_length:
                raise ValueError  # the video is too short
        except (ValueError, OverflowError):
            duration_error = text(language, 'bad_duration')
        set_label(self.ui.label_number_seq_error, number_error)
        set_label(self.ui.label_duration_seq_error, duration_error)
        return not number_error and not duration_error

    def clear_graph(self):
        self.curve = self.flag_points = None
        self.ui.graphWidget.clear()

    def update_graph(self, signal, flagged):
        """Draw the (smoothed) movement signal, with frames showing several people in red."""
        if self.curve is None:
            return
        smoothed = smooth(signal, SETTINGS['movement_smoothing_seconds'])
        self.curve.setData([self.video_fps * i for i in range(len(smoothed))], smoothed)
        self.flag_points.setData([self.video_fps * i for i in flagged], [0.0] * len(flagged))

    def on_movements_ready(self, signal, flagged):
        """Select the most active sequences once the signal is complete, then cut them."""
        if signal is None:
            self.finish(status=lambda: text(language, 'stopped'))
            return
        smoothed = smooth(signal, SETTINGS['movement_smoothing_seconds'])
        self.update_graph(signal, flagged)
        starts, _ = select_sequences(smoothed, self.duration, self.number_sequences, flagged)

        if len(starts) < self.number_sequences:
            set_label(self.ui.label_number_seq_error,
                      self.tr("Only ") + str(len(starts)) + self.tr(" sequences were found"))

        for start in starts:  # show the selected sequences on the graph
            self.ui.graphWidget.addItem(pyqtgraph.LinearRegionItem(
                values=(self.video_fps * start, self.video_fps * (start + self.duration)),
                movable=False, brush=pyqtgraph.mkBrush(46, 160, 67, 70)))

        if not starts:
            self.finish()
            return
        self.cut_video(starts)

    def cut_video(self, starts):
        """Cut the selected sequences in the background."""
        self.ui.pushButton_Stop.setEnabled(False)
        self.ui.progressBar.setValue(self.ui.progressBar.maximum())
        self.set_texts(status=lambda: text(language, 'cutting'))
        self.cut_worker = CutWorker(self.video_path, starts, self.duration, self.results_folder())
        self.cut_worker.failed.connect(self.on_worker_failed)
        self.cut_worker.done.connect(lambda: self.finish(result=self.finished_text()))
        self.cut_worker.start()

    def running_workers(self):
        return super().running_workers() + [w for w in (self.cut_worker,) if w is not None and w.isRunning()]


class Pose_estimator(ProgramWindow):
    several_videos = True
    FPS_CHOICES = (15, 10, 5, 2, 1)

    def __init__(self, Screen_height, Screen_width):
        super().__init__()
        self.videos_paths = []
        self.max_fps = None     # lowest frame rate of the chosen videos
        self.position = (1, 1)  # video being analysed, number of videos
        self.ui = Pose_design_window(Screen_height, Screen_width)
        self.setup()
        self.ui.comboBox_frames.currentIndexChanged.connect(self.on_frames_chosen)

    def retranslateUi(self):
        super().retranslateUi()
        self.setWindowTitle(f"AGMA {text(language, 'pose_title')}")
        self.ui.label_frames.setText(text(language, 'frames'))
        self.ui.spinBox_fps.setSuffix(text(language, 'per_second_suffix'))
        self.ui.checkBox_save.setText(self.tr("Save processed images"))
        self.fill_frames()

    def fill_frames(self):
        """Choices of frames per second that the videos allow; 0 is every frame and -1 another number."""
        box, chosen = self.ui.comboBox_frames, self.ui.comboBox_frames.currentData()
        box.blockSignals(True)
        box.clear()
        box.addItem(text(language, 'every_frame'), 0)
        for fps in self.FPS_CHOICES:
            if self.max_fps is None or fps <= self.max_fps:
                box.addItem(text(language, 'per_second', n=fps), fps)
        box.addItem(text(language, 'other'), -1)
        box.setCurrentIndex(max(0, box.findData(chosen)))
        box.blockSignals(False)
        self.ui.spinBox_fps.setMaximum(max(1, self.max_fps if self.max_fps is not None else 999))
        self.on_frames_chosen()

    def on_frames_chosen(self):
        self.ui.spinBox_fps.setVisible(self.ui.comboBox_frames.currentData() == -1)

    def use_videos(self, paths, infos):
        self.videos_paths = paths
        self.max_fps = min(fps for _, fps in infos) if infos else None
        self.video_length = infos[0][0] if infos else 0
        self.position = (1, len(paths))
        self.fill_frames()

    def video_description(self):
        if not self.videos_paths:
            return ''
        name = os.path.basename(self.videos_paths[0])
        others = len(self.videos_paths) - 1
        return text(language, 'videos', name=name, n=others) if others else name

    def path(self):
        """Return the directory path of the selected videos."""
        return os.path.dirname(self.videos_paths[0])

    def open_results(self):
        open_folder(os.path.join(self.path(), "Pose_estimations"))

    def set_running(self, running):
        super().set_running(running)
        for widget in (self.ui.comboBox_frames, self.ui.spinBox_fps, self.ui.checkBox_save):
            widget.setEnabled(not running)

    def prefix(self):
        i, n = self.position
        return text(language, 'video_of', i=i, n=n) + ' · ' if n > 1 else ''

    def run(self):
        """Analyse the selected videos one after the other in a background thread."""
        number_fps = self.ui.comboBox_frames.currentData()
        if number_fps == -1:
            number_fps = self.ui.spinBox_fps.value()
        worker = PoseWorker(self.videos_paths, number_fps, self.ui.checkBox_save.isChecked(), self.path())
        worker.video_started.connect(self.on_video_started)
        worker.fps_checked.connect(self.on_fps_checked)
        worker.done.connect(self.on_done)
        self.begin(worker)

    def on_video_started(self, idx, total, video_length):
        self.position = (idx + 1, total)
        self.video_length = video_length
        self.ui.progressBar.setMaximum(max(1, video_length))
        self.reset_progress()

    def on_fps_checked(self, valid):
        if not valid:  # the frame rate of the video is unknown
            self.on_worker_failed(self.tr("Please choose a valid FPS!"))

    def on_done(self):
        if self.worker.stopped():
            self.finish(result=lambda: text(language, 'stopped_saved'))
        else:
            self.finish(result=self.finished_text())


def main():
    global app, translator, language
    language = "en"
    # Windows display scaling (125 %, 150 %...); macOS does it on its own
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    translator = QTranslator()
    ScreenSize = QtGui.QGuiApplication.primaryScreen().availableGeometry()
    window = First_window(ScreenSize.height(),ScreenSize.width())
    window.show()
    app.exec_()
    if not window.closed_manually:
        if program == "sequence_selector":
            w = Sequence_selector(ScreenSize.height(),ScreenSize.width())
        else:
            w = Pose_estimator(ScreenSize.height(), ScreenSize.width())
        w.show()
        sys.exit(app.exec_())


if __name__ == "__main__":
    main()
