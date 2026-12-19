import base64
import queue
import time


def worker(mode, frames, stop):
    import cv2
    import mediapipe as mp

    from core.agent_loader import config
    from vision_ar.marker_tracker import track

    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        hands = mp.solutions.hands.Hands(max_num_hands=1, model_complexity=0)
        detector = cv2.aruco.ArucoDetector(
            cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        )
        previous = None
        since = last = 0
        start = None
        while not stop.is_set():
            ok, image = cam.read()
            if not ok:
                break
            image = cv2.resize(image, (640, 480))
            markers = []
            if mode == "ar_hud":
                corners, ids, _ = detector.detectMarkers(image)
                if ids is not None:
                    markers = track(corners, ids, config.get("camera_calibration"))
            result = hands.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            points = []
            gesture = ""
            now = time.monotonic()
            if result.multi_hand_landmarks:
                points = [[p.x, p.y] for p in result.multi_hand_landmarks[0].landmark]
                x = points[0][0]
                if start is None or now - start[1] > 0.7:
                    start = (x, now)
                if abs(x - start[0]) > 0.20:
                    gesture = "swipe_right" if x > start[0] else "swipe_left"
                    start = None
                elif sum((a - b) ** 2 for a, b in zip(points[4], points[8])) < 0.003:
                    gesture = "pinch"
                elif all(points[i][1] < points[i - 2][1] for i in [8, 12, 16, 20]):
                    gesture = "palm"
            if previous != gesture:
                previous, since = gesture, now
            event = ""
            if (
                gesture
                and (gesture.startswith("swipe") or now - since > 0.4)
                and now - last > 1
            ):
                event = gesture
                last = now
                since = now + 60
            frame = base64.b64encode(cv2.imencode(".jpg", image, [1, 65])[1]).decode()
            try:
                frames.put_nowait(
                    dict(frame=frame, points=points, markers=markers, gesture=event)
                )
            except queue.Full:
                pass
            time.sleep(0.06 if points else 0.12)
    finally:
        cam.release()
        if "hands" in locals():
            hands.close()
