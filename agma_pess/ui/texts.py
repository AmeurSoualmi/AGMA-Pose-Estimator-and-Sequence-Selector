"""Texts of the interface that are not in assets/translations/french.qm, in English and French."""

TEXTS = {
    'en': {
        # start window
        'load_config': 'Loading the configuration…',
        'load_models': 'Loading the models…',
        'load_done': 'Models loaded',
        'load_error': 'The models could not be loaded',
        'pose_title': 'Pose Estimator',
        'pose_about': 'Finds the infant in each frame and saves the position of the joints to Excel',
        'sequence_title': 'Sequence Selector',
        'sequence_about': 'Finds where the infant moves the most and cuts those parts into short videos',
        # video area
        'drop_one': 'Drop a video here\nor click to choose one',
        'drop_many': 'Drop one or more videos here\nor click to choose them',
        'unreadable': 'This video cannot be read: {name}',
        'video_files': 'Video files',
        # settings
        'frames': 'Frames to analyse',
        'every_frame': 'Every frame',
        'per_second': '{n} per second',
        'other': 'Other…',
        'per_second_suffix': ' per second',
        'example': 'e.g. {value}',
        'videos': '{name} and {n} more',
        'bad_duration': 'Please choose a valid duration!',
        # progress
        'stop_hint': 'Stopping…',
        'starting': 'Starting…',
        'video_of': 'Video {i} of {n}',
        'left_soon': 'less than a minute left',
        'left_min': 'about {m} min left',
        'left_hour': 'about {h} h {m} min left',
        'cutting': 'Cutting the sequences…',
        'finished': 'Finished in {time}',
        'stopped': 'Stopped',
        'stopped_saved': 'Stopped. The frames analysed so far are saved.',
        'failed': 'The analysis failed',
        'open_results': 'Open results',
    },
    'fr': {
        'load_config': 'Chargement de la configuration…',
        'load_models': 'Chargement des modèles…',
        'load_done': 'Modèles chargés',
        'load_error': 'Les modèles n’ont pas pu être chargés',
        'pose_title': 'Estimateur de pose',
        'pose_about': 'Repère le nourrisson sur chaque image et enregistre la position de ses articulations dans Excel',
        'sequence_title': 'Sélecteur de séquences',
        'sequence_about': 'Trouve les moments où le nourrisson bouge le plus et les découpe en courtes vidéos',
        'drop_one': 'Déposez une vidéo ici\nou cliquez pour en choisir une',
        'drop_many': 'Déposez une ou plusieurs vidéos ici\nou cliquez pour les choisir',
        'unreadable': 'Impossible de lire cette vidéo : {name}',
        'video_files': 'Fichiers vidéo',
        'frames': 'Images à analyser',
        'every_frame': 'Toutes les images',
        'per_second': '{n} par seconde',
        'other': 'Autre…',
        'per_second_suffix': ' par seconde',
        'example': 'ex. {value}',
        'videos': '{name} et {n} de plus',
        'bad_duration': 'Sélectionnez une durée valide !',
        'stop_hint': 'Arrêt en cours…',
        'starting': 'Démarrage…',
        'video_of': 'Vidéo {i} sur {n}',
        'left_soon': 'moins d’une minute restante',
        'left_min': 'environ {m} min restantes',
        'left_hour': 'environ {h} h {m} min restantes',
        'cutting': 'Découpage des séquences…',
        'finished': 'Terminé en {time}',
        'stopped': 'Arrêté',
        'stopped_saved': 'Arrêté. Les images déjà analysées sont enregistrées.',
        'failed': 'L’analyse a échoué',
        'open_results': 'Ouvrir les résultats',
    },
}


def text(language, key, **values):
    return TEXTS[language][key].format(**values)


def duration(seconds):
    """Length of time, the same in both languages: 42 s, 3 min 05 s, 1 h 02 min."""
    seconds = int(round(seconds))
    if seconds < 60:
        return f'{seconds} s'
    if seconds < 3600:
        return f'{seconds // 60} min {seconds % 60:02d} s'
    return f'{seconds // 3600} h {seconds % 3600 // 60:02d} min'


def time_left(language, seconds):
    if seconds < 60:
        return text(language, 'left_soon')
    minutes = int(round(seconds / 60))
    if minutes < 60:
        return text(language, 'left_min', m=minutes)
    return text(language, 'left_hour', h=minutes // 60, m=minutes % 60)
