import cv2
import numpy as np


def track(corners, ids, calibration=None):
    if ids is None:
        return []
    camera = np.array(
        calibration["matrix"]
        if calibration
        else [[640, 0, 320], [0, 640, 240], [0, 0, 1]],
        dtype=float,
    )
    distortion = np.array(
        calibration["distortion"] if calibration else [0] * 5, dtype=float
    )
    base = np.array(
        [[-0.5, 0.5, 0], [0.5, 0.5, 0], [0.5, -0.5, 0], [-0.5, -0.5, 0]], float
    )
    result = []
    for index, points in zip(ids.flatten(), corners):
        ok, rotation, translation = cv2.solvePnP(
            base,
            points.reshape(4, 2).astype(float),
            camera,
            distortion,
            flags=cv2.SOLVEPNP_IPPE_SQUARE,
        )
        if not ok:
            continue
        top, _ = cv2.projectPoints(
            base + [0, 0, 0.6], rotation, translation, camera, distortion
        )
        result.append(
            dict(
                id=int(index),
                base=points.reshape(4, 2).tolist(),
                top=top.reshape(4, 2).tolist(),
                rotation=rotation.flatten().tolist(),
                translation=translation.flatten().tolist(),
            )
        )
    return result
