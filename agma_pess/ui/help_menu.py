"""The Help menu shared by the three windows: About, licence, third-party notices, citation, tutorial.

On macOS everything but the tutorial goes to the application menu (AGMA-PESS, at the top of the
screen); on Windows and Linux everything is in the Help menu of the window.
"""
import sys

from PyQt5 import QtCore, QtGui, QtWidgets

from .. import __version__

SOURCE_URL = 'https://github.com/AmeurSoualmi/AGMA-Pose-Estimator-and-Sequence-Selector'
TUTORIAL_URL = ('https://www.frontiersin.org/journals/pediatrics/articles/'
                '10.3389/fped.2024.1465632/full#supplementary-material')

CITATION = """Soualmi A, Alata O, Ducottet C, Petitjean-Robert A, Plat A, Patural H, Giraud A. \
AGMA-PESS: a deep learning-based infant pose estimator and sequence selector software for general \
movement assessment. Frontiers in Pediatrics. 2024; doi: 10.3389/fped.2024.1465632.

Soualmi A, Ducottet C, Patural H, Giraud A, Alata O. A 3D pose estimation framework for preterm \
infants hospitalized in the Neonatal Unit. Multimedia Tools and Applications. 2023; \
doi: 10.1007/s11042-023-16333-6."""

# The French texts are here because only the compiled french.qm is in the project.
TEXTS = {
    'en': {
        'menu': 'Help',
        'about': 'About AGMA-PESS',
        'licence': 'Licence',
        'notices': 'Third-party notices',
        'cite': 'How to cite',
        'tutorial': 'Tutorial (web page)',
        'copy': 'Copy',
        'close': 'Close',
        'missing': 'File not found: {}',
        'about_text': (
            '<h2>AGMA-PESS</h2>'
            '<p>Version {version}</p>'
            '<p>Infant pose estimator and sequence selector for general movement assessment.</p>'
            '<p>Copyright (C) 2024 AGMA-PESS Authors</p>'
            '<p>This program is free software: you can redistribute it and/or modify it under the terms '
            'of the GNU General Public License version 3. It comes with ABSOLUTELY NO WARRANTY. '
            'See {licence_menu} &gt; Licence for the details.</p>'
            '<p>Source code:<br><a href="{url}">{url}</a></p>'),
    },
    'fr': {
        'menu': 'Aide',
        'about': 'À propos d’AGMA-PESS',
        'licence': 'Licence',
        'notices': 'Composants tiers',
        'cite': 'Comment citer',
        'tutorial': 'Tutoriel (page web)',
        'copy': 'Copier',
        'close': 'Fermer',
        'missing': 'Fichier introuvable : {}',
        'about_text': (
            '<h2>AGMA-PESS</h2>'
            '<p>Version {version}</p>'
            '<p>Estimation de la pose du nourrisson et sélection de séquences pour l’évaluation '
            'des mouvements généraux.</p>'
            '<p>Copyright (C) 2024 AGMA-PESS Authors</p>'
            '<p>Ce programme est un logiciel libre : vous pouvez le redistribuer et/ou le modifier selon '
            'les termes de la licence publique générale GNU, version 3. Il est fourni SANS AUCUNE GARANTIE. '
            'Voir {licence_menu} &gt; Licence pour les détails.</p>'
            '<p>Code source :<br><a href="{url}">{url}</a></p>'),
    },
}


_shared = None  # the only HelpMenu on macOS


def add_help_menu(window, language='en'):
    """Give a QMainWindow the Help menu; returns its HelpMenu.

    On macOS the windows share one menu bar, the one of the application: with one per window,
    the items of a closed window stay in the application menu and appear twice.
    """
    global _shared
    if sys.platform != 'darwin':
        return HelpMenu(window, window.menuBar(), language)
    if _shared is None:
        _shared = HelpMenu(window, QtWidgets.QMenuBar(), language)
    else:
        _shared.window = window
        _shared.set_language(language)
    return _shared


class HelpMenu:
    """The Help menu. Call set_language when the language changes."""

    def __init__(self, window, menu_bar, language='en'):
        self.window = window
        self.menu_bar = menu_bar
        self.menu = menu_bar.addMenu('')
        self.actions = {}
        for name, slot in (('about', self.show_about), ('licence', self.show_licence),
                           ('notices', self.show_notices), ('cite', self.show_citation),
                           ('tutorial', self.open_tutorial)):
            action = QtWidgets.QAction(menu_bar)
            # Only used on macOS: where the action goes (NoRole: it stays in the Help menu).
            action.setMenuRole({'about': QtWidgets.QAction.AboutRole, 'tutorial': QtWidgets.QAction.NoRole}
                               .get(name, QtWidgets.QAction.ApplicationSpecificRole))
            action.triggered.connect(lambda checked=False, slot=slot: slot())
            self.menu.addAction(action)
            self.actions[name] = action
        self.set_language(language)

    def set_language(self, language):
        self.texts = TEXTS.get(language, TEXTS['en'])
        self.menu.setTitle(self.texts['menu'])
        for name, action in self.actions.items():
            action.setText(self.texts[name])

    # ------------------------------------------------------------------ actions
    def show_about(self):
        licence_menu = 'AGMA-PESS' if sys.platform == 'darwin' else self.texts['menu']
        label = QtWidgets.QLabel(self.texts['about_text'].format(
            version=__version__, url=SOURCE_URL, licence_menu=licence_menu))
        label.setTextFormat(QtCore.Qt.RichText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(QtCore.Qt.TextBrowserInteraction)
        label.setOpenExternalLinks(True)
        self._dialog('about', label, 480, 0).exec_()

    def show_licence(self):
        self._text_dialog('licence', self._read('LICENSE'), fixed_width=True).exec_()

    def show_notices(self):
        self._text_dialog('notices', self._read('THIRD_PARTY_NOTICES.txt'), fixed_width=True).exec_()

    def show_citation(self):
        self._text_dialog('cite', CITATION, copy=True, width=600, height=300).exec_()

    def open_tutorial(self):
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(TUTORIAL_URL))

    # ------------------------------------------------------------------ helpers
    def _read(self, name):
        """Text of a file of the application folder (the current folder, see windows.py)."""
        try:
            with open(name, encoding='utf-8') as f:
                return f.read()
        except OSError:
            return self.texts['missing'].format(name)

    def _text_dialog(self, name, text, fixed_width=False, copy=False, width=720, height=600):
        view = QtWidgets.QPlainTextEdit(text)
        view.setReadOnly(True)
        if fixed_width:
            view.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        return self._dialog(name, view, width, height, text if copy else None)

    def _dialog(self, name, content, width, height, copy_text=None):
        dialog = QtWidgets.QDialog(self.window)
        dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        dialog.setWindowTitle(self.texts[name])
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(content)
        buttons = QtWidgets.QDialogButtonBox()
        close = buttons.addButton(self.texts['close'], QtWidgets.QDialogButtonBox.RejectRole)
        close.setDefault(True)
        buttons.rejected.connect(dialog.reject)
        if copy_text is not None:
            copy = buttons.addButton(self.texts['copy'], QtWidgets.QDialogButtonBox.ActionRole)
            copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(copy_text))
        layout.addWidget(buttons)
        if not height:  # as tall as the wrapped text needs at this width
            height = layout.totalHeightForWidth(width)
            dialog.setMinimumSize(width, height)
        dialog.resize(width, height)
        return dialog
