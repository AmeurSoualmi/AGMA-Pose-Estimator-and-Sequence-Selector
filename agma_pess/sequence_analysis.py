"""Movement signal and selection of the most active sequences (Sequence Selector).

The video is sampled once per second. For each sampled frame with exactly one
person, the movement since the previous detected frame is

    100 * (sum over reliable joints of the distance each joint moved) / body size
        * (17 / number of reliable joints)

i.e. the summed joint displacement expressed in percent of the infant's size, so it
does not depend on how close the camera is. The body size is the diagonal of the
detection box (average of the two frames). A joint is reliable when its confidence is
at least `min_confidence` in both frames; the sum is rescaled to 17 joints so hidden
joints do not lower the score. With fewer than `min_visible` reliable joints the
pose is unreliable and the movement counts as 0.

Frames where no one, or more than one person, is detected count as 0. Frames with
two or more people (typically a caregiver's hands) are also flagged, and no sequence
is allowed to contain them.

The signal is smoothed with a centred moving average before the sequences are chosen.
"""
import numpy as np

NUM_JOINTS = 17


class MovementTracker:
    """Builds the movement signal one sampled frame at a time."""

    def __init__(self, min_confidence=0.2, min_visible=6):
        self.min_confidence = min_confidence
        self.min_visible = min_visible
        self.signal = [0.0]
        self.flagged = []      # indexes in `signal` where several people were detected
        self._detected = 0     # frames with exactly one person so far
        self._previous = None  # PoseResult of the previous such frame

    def add(self, result):
        """Add the PoseResult of the next sampled frame."""
        if result.n_people != 1:
            if result.n_people >= 2:
                self.flagged.append(len(self.signal))
            self.signal.append(0.0)
            return
        self._detected += 1
        if self._detected > 1:
            self.signal.append(self.movement(self._previous, result))
        self._previous = result

    def movement(self, prev, cur):
        reliable = (prev.scores[:, 0] >= self.min_confidence) & (cur.scores[:, 0] >= self.min_confidence)
        n = int(reliable.sum())
        if n < self.min_visible:
            return 0.0
        size = (box_diagonal(prev.box) + box_diagonal(cur.box)) / 2
        if size <= 0:
            return 0.0
        moved = np.linalg.norm(cur.keypoints[reliable] - prev.keypoints[reliable], axis=1).sum()
        return float(100.0 * moved / size * NUM_JOINTS / n)


def box_diagonal(box):
    (x1, y1), (x2, y2) = box
    return float(np.hypot(x2 - x1, y2 - y1))


def smooth(signal, window):
    """Centred moving average over `window` samples (shorter at the edges)."""
    s = np.asarray(signal, dtype=np.float64)
    window = int(window)
    if window <= 1 or len(s) == 0:
        return s
    kernel = np.ones(window)
    total = np.convolve(s, kernel, mode='same')
    count = np.convolve(np.ones_like(s), kernel, mode='same')
    return total / count


def select_sequences(signal, duration, number, excluded=()):
    """Start indexes of the `number` most active non-overlapping windows of `duration` samples.

    Windows containing an excluded index are skipped. Two selected windows are more than
    `duration` samples apart. Returns (starts, n_windows_excluded).
    """
    s = np.asarray(signal, dtype=np.float64)
    n_windows = len(s) - duration
    if n_windows <= 0 or number <= 0:
        return [], 0
    csum = np.concatenate([[0.0], np.cumsum(s)])
    sums = csum[duration:duration + n_windows] - csum[:n_windows]

    bad = np.zeros(len(s), dtype=np.int64)
    for i in excluded:
        if 0 <= i < len(s):
            bad[i] = 1
    bad_csum = np.concatenate([[0], np.cumsum(bad)])
    valid = (bad_csum[duration:duration + n_windows] - bad_csum[:n_windows]) == 0

    starts = []
    for a in np.argsort(-sums, kind='stable'):
        if not valid[a]:
            continue
        if all(abs(int(a) - b) > duration for b in starts):
            starts.append(int(a))
            if len(starts) == number:
                break
    return starts, int((~valid).sum())
