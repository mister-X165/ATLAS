import asyncio
import base64

import cv2
import numpy as np

from vision_ar.snapshot_vlm import analyze

image = np.full((480, 640, 3), 255, dtype=np.uint8)
cv2.circle(image, (320, 240), 160, (0, 0, 255), -1)
jpeg = base64.b64encode(cv2.imencode(".jpg", image)[1]).decode()
answer = asyncio.run(analyze(jpeg, "private"))
print(answer[:300])
assert any(word in answer.lower() for word in ("красн", "red")), answer
