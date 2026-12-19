"""Explicit local enrollment and face verification. Only embeddings are stored."""

import time
from pathlib import Path

from vision_ar import face_lock

template = Path("config/owner.key")


def models():
    import cv2

    return (
        cv2.FaceDetectorYN.create(
            "weights/face_detection_yunet.onnx", "", (640, 480), 0.9
        ),
        cv2.FaceRecognizerSF.create("weights/face_recognition_sface.onnx", ""),
    )


def sample(detector, recognizer, frame):
    detector.setInputSize((frame.shape[1], frame.shape[0]))
    _, faces = detector.detect(frame)
    if faces is None or len(faces) != 1:
        return None
    return recognizer.feature(recognizer.alignCrop(frame, faces[0])).flatten().copy()


def capture(enroll=False):
    import cv2
    import numpy as np

    detector, recognizer = models()
    expected = None if enroll else np.fromfile(template, dtype=np.float32)
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        until = time.monotonic() + 8
        accepted = []
        while time.monotonic() < until:
            ok, image = cam.read()
            if not ok:
                return False
            vector = sample(detector, recognizer, image)
            if vector is None or (
                not enroll
                and recognizer.match(
                    vector[None], expected[None], cv2.FaceRecognizerSF_FR_COSINE
                )
                < 0.52
            ):
                accepted.clear()
                continue
            accepted.append(vector)
            if len(accepted) == 4:
                if enroll:
                    with template.open("xb") as stream:
                        np.mean(accepted, axis=0).tofile(stream)
                return True
        return False
    finally:
        cam.release()


if __name__ == "__main__":
    import getpass

    if not face_lock.file.exists() or not face_lock.verify(getpass.getpass("PIN: ")):
        raise SystemExit("Сначала задайте PIN")
    if input("Сохранить локальный шаблон лица? Введите ДА: ") == "ДА":
        print("Готово" if capture(True) else "Повторите попытку")
