"""Infant detection and pose estimation with ONNX Runtime (no PyTorch needed).

The two ONNX models, in the models folder:
  models/rtmdet_tiny.onnx       RTMDet-tiny (COCO, OpenMMLab, Apache-2.0), person class only
  models/pose_hrnet.onnx        DarkPose HRNet-W32 retrained on infants

The models run on the GPU when one is found (DirectML on any Windows GPU, CUDA on
NVIDIA, CoreML on Mac), otherwise on the CPU.
"""
import os
from collections import namedtuple

import cv2
import numpy as np
import onnxruntime as ort

ort.set_default_logger_severity(3)  # errors only

from .hrnet.config import cfg
from .hrnet.core.inference import get_final_preds
from .hrnet.utils.transforms import get_affine_transform

DETECTOR_SIZE = 640  # RTMDet input: the frame fits in 640x640, padded with grey (114)
DETECTOR_MEAN = np.array([103.53, 116.28, 123.675], dtype=np.float32)  # BGR
DETECTOR_STD = np.array([57.375, 57.12, 58.395], dtype=np.float32)
POSE_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
POSE_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# GPU backends, best first. The CPU is used when none of them works.
GPU_PROVIDERS = [
    'CUDAExecutionProvider',
    'DmlExecutionProvider',
    'CoreMLExecutionProvider',
]
PROVIDER_NAMES = {
    'CUDAExecutionProvider': 'NVIDIA CUDA',
    'DmlExecutionProvider': 'DirectML (GPU)',
    'CoreMLExecutionProvider': 'Apple CoreML',
    'CPUExecutionProvider': 'CPU',
}

class PoseResult(namedtuple('PoseResult', 'people keypoints scores box')):
    """One result per frame.

    people     list of person boxes detected above the threshold
    keypoints  (17, 2) in frame pixels, or None unless exactly one person was found
    scores     (17, 1) keypoint confidences, or None
    box        ((x1, y1), (x2, y2)) of the infant, or None
    """
    __slots__ = ()

    @property
    def n_people(self):
        return len(self.people)


def box_to_center_scale(box, model_image_width, model_image_height):
    """Centre and scale (in units of 200 px, padded by 25 %) of a box, as in HRNet."""
    (x1, y1), (x2, y2) = box
    center = np.zeros((2), dtype=np.float32)
    box_width, box_height = x2 - x1, y2 - y1
    center[0] = x1 + box_width * 0.5
    center[1] = y1 + box_height * 0.5
    aspect_ratio = model_image_width * 1.0 / model_image_height
    if box_width > aspect_ratio * box_height:
        box_height = box_width * 1.0 / aspect_ratio
    elif box_width < aspect_ratio * box_height:
        box_width = box_height * aspect_ratio
    scale = np.array([box_width * 1.0 / 200, box_height * 1.0 / 200], dtype=np.float32)
    if center[0] != -1:
        scale = scale * 1.25
    return center, scale


def detector_input(frame_bgr):
    """RTMDet test preprocessing: keep-ratio resize to fit 640x640, grey padding at the
    bottom/right, BGR normalised. Returns the input, the x/y scale and the resized size."""
    fh, fw = frame_bgr.shape[:2]
    scale = min(DETECTOR_SIZE / max(fh, fw), DETECTOR_SIZE / min(fh, fw))
    w, h = int(fw * scale + 0.5), int(fh * scale + 0.5)
    padded = np.full((DETECTOR_SIZE, DETECTOR_SIZE, 3), 114, np.uint8)
    padded[:h, :w] = cv2.resize(frame_bgr, (w, h), interpolation=cv2.INTER_LINEAR)
    image = ((padded.astype(np.float32) - DETECTOR_MEAN) / DETECTOR_STD).transpose(2, 0, 1)[None]
    return np.ascontiguousarray(image), (w / fw, h / fh), (h, w)


def person_boxes(boxes, scores, threshold, overlap):
    """Person boxes above the threshold, best first. Boxes overlapping a better one by more
    than `overlap` (intersection over union) are dropped as duplicates of the same person."""
    keep = scores > threshold
    boxes, scores = boxes[keep], scores[keep]
    if len(boxes) == 0:
        return []
    xywh = [[float(x1), float(y1), float(x2 - x1), float(y2 - y1)] for x1, y1, x2, y2 in boxes]
    idx = np.asarray(cv2.dnn.NMSBoxes(xywh, scores.tolist(), threshold, overlap)).reshape(-1)
    idx = idx[np.argsort(-scores[idx])]
    return [((b[0], b[1]), (b[2], b[3])) for b in boxes[idx]]


class PoseEngine:
    """Runs the detector and the pose model on batches of frames."""

    def __init__(self, models_dir='models', device='auto', threshold=0.4, overlap=0.4, batch_size=4):
        """
        device:    'auto' (the GPU if one is found, otherwise the CPU) or 'cpu'
        threshold: person score needed to count a detection
        overlap:   boxes overlapping more than this are taken as the same person
        """
        self.threshold = threshold
        self.overlap = overlap
        self.batch_size = max(1, int(batch_size))
        self.pose_w, self.pose_h = int(cfg.MODEL.IMAGE_SIZE[0]), int(cfg.MODEL.IMAGE_SIZE[1])

        self.detector_path = self._model_file(models_dir, 'rtmdet_tiny')
        self.pose_path = self._model_file(models_dir, 'pose_hrnet')

        available = ort.get_available_providers()
        gpus = [] if device == 'cpu' else [p for p in GPU_PROVIDERS if p in available]
        self.detector = self._load(self.detector_path, gpus,
                                   {'image': np.zeros((1, 3, DETECTOR_SIZE, DETECTOR_SIZE), np.float32)})
        # The pose model always gets batch_size crops (see estimate), so the test run uses that size:
        # CoreML compiles the model for each new input size (seconds each time) and keeps only the last.
        self.pose = self._load(self.pose_path, gpus,
                               {'crop': np.zeros((self.batch_size, 3, self.pose_h, self.pose_w), np.float32)})

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _model_file(models_dir, name):
        path = os.path.join(models_dir, name + '.onnx')
        if not os.path.exists(path):
            raise FileNotFoundError(
                f'{path} is missing. Put the ONNX models (rtmdet_tiny.onnx and pose_hrnet.onnx) '
                f'in the "{models_dir}" folder.')
        return path

    @staticmethod
    def _session(path, provider):
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        if provider == 'DmlExecutionProvider':  # DirectML requirements
            so.enable_mem_pattern = False
            so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        providers = [provider] if provider == 'CPUExecutionProvider' else [provider, 'CPUExecutionProvider']
        return ort.InferenceSession(path, so, providers=providers)

    def _load(self, path, gpus, test_feed):
        """Session on the first GPU backend that can run the model, otherwise on the CPU."""
        for provider in gpus:
            try:
                sess = self._session(path, provider)
                if sess.get_providers()[0] == provider:
                    sess.run(None, test_feed)  # some GPUs/drivers only fail when running
                    return sess
            except Exception:
                pass
        return self._session(path, 'CPUExecutionProvider')

    def describe(self):
        """Human-readable summary of the backends in use."""
        d = PROVIDER_NAMES.get(self.detector.get_providers()[0], self.detector.get_providers()[0])
        p = PROVIDER_NAMES.get(self.pose.get_providers()[0], self.pose.get_providers()[0])
        return f'detector on {d}, pose model on {p}'

    # ------------------------------------------------------------------ inference
    def detect(self, frame_bgr):
        """All person boxes in one BGR frame, in frame pixels."""
        image, (sx, sy), (h, w) = detector_input(frame_bgr)
        boxes, scores = self.detector.run(None, {'image': image})
        boxes[:, [0, 2]] = boxes[:, [0, 2]].clip(0, w)
        boxes[:, [1, 3]] = boxes[:, [1, 3]].clip(0, h)
        boxes = boxes / np.array([sx, sy, sx, sy], dtype=np.float32)
        return person_boxes(boxes, scores, self.threshold, self.overlap)

    def estimate(self, frames_bgr):
        """Detect the infant and estimate its pose on a list of BGR frames.

        Returns a list of PoseResult, one per frame.
        """
        boxes = [self.detect(f) for f in frames_bgr]
        frames_rgb = [cv2.cvtColor(f, cv2.COLOR_BGR2RGB) for f in frames_bgr]

        results = [PoseResult(b, None, None, None) for b in boxes]
        crops, centers, scales, owners = [], [], [], []
        for i, (rgb, frame_boxes) in enumerate(zip(frames_rgb, boxes)):
            if len(frame_boxes) != 1:
                continue
            center, scale = box_to_center_scale(frame_boxes[0], self.pose_w, self.pose_h)
            trans = get_affine_transform(center, scale, 0, cfg.MODEL.IMAGE_SIZE)
            crop = cv2.warpAffine(rgb, trans, (self.pose_w, self.pose_h), flags=cv2.INTER_LINEAR)
            crops.append(((crop.astype(np.float32) / 255. - POSE_MEAN) / POSE_STD).transpose(2, 0, 1))
            centers.append(center)
            scales.append(scale)
            owners.append(i)

        for start in range(0, len(crops), self.batch_size):
            batch = np.zeros((self.batch_size, 3, self.pose_h, self.pose_w), np.float32)
            chunk = crops[start:start + self.batch_size]
            batch[:len(chunk)] = chunk  # a short batch is padded with blank crops, whose output is dropped
            heatmaps = self.pose.run(None, {'crop': batch})[0][:len(chunk)].astype(np.float32)
            sl = slice(start, start + len(chunk))
            preds, maxvals = get_final_preds(cfg, heatmaps, np.asarray(centers[sl]), np.asarray(scales[sl]))
            for k, i in enumerate(owners[sl]):
                results[i] = PoseResult(boxes[i], preds[k], maxvals[k], boxes[i][0])
        return results
