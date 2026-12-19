# Технологии ATLAS

## Дополнения

- [SmolVLM 500M Q8](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF) обрабатывает локальные кадры. LM Studio показала 520,32 МиБ при загрузке. Обе контрольные суммы SHA-256 совпали с метаданными репозитория.
- Для поиска лица и сравнения локальных шаблонов используются [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) и [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface). Порог косинусного сходства 0,52 выбран для этой сборки. Калибровка на владельце не проводилась.
- Для визуальной привязки используются OpenCV solvePnP с IPPE Square и проекция координат. При отсутствии калибровки матрица камеры приблизительная.
- Для библиографии используется [Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/). Для текущей погоды используется [Open-Meteo](https://open-meteo.com/). Поисковая выдача запрашивается в формате RSS Bing.
- Автоматические проверки запускаются через [pytest](https://github.com/pytest-dev/pytest) 9.2.0. Браузерный прогон использует временную базу и рабочую папку.

## Основные компоненты

Проверенные версии окружения перечислены в ../versions.txt.

- [LM Studio](https://github.com/lmstudio-ai/docs) и HTTPX 0.29.0 используют уже скачанную Qwen и потоковый OpenAI-совместимый интерфейс. Установлен один слот запросов модели.
- [FastAPI](https://github.com/fastapi/fastapi) 0.162.5 и Pydantic 2.14.4 дают WebSocket и проверку входных событий. SQLite FTS5 из Python 3.10 хранит историю и индекс без отдельного сервера.
- [Whisper base](https://huggingface.co/Systran/faster-whisper-base) с faster-whisper 1.2.1 работает на CPU int8 с VAD. [Piper](https://github.com/OHF-Voice/piper1-gpl) 1.9.2 и [Ирина](https://huggingface.co/rhasspy/piper-voices/tree/main/ru/ru_RU/irina/medium) обеспечивают локальный русский синтез.
- [pypdf](https://github.com/py-pdf/pypdf) 7.4.1 и python-docx 1.2.0 извлекают текст локально. [Playwright](https://github.com/microsoft/playwright-python) 1.66.1 запускает отдельный сеанс установленного Chrome.
- [Telegram Bot API](https://core.telegram.org/bots/api) и [поиск X](https://docs.x.com/x-api/posts/search-recent-posts) подключены через HTTPX для короткого набора операций.
- [MediaPipe](https://github.com/google-ai-edge/mediapipe) 0.10.21 поддерживает Hands на CPU. OpenCV contrib 4.11.0.86 содержит ArUco. [Three.js](https://github.com/mrdoob/three.js/tree/r160) r160 и [контуры стран](https://github.com/johan/world.geo.json) загружаются с диска. Оранжевые линии глобуса иллюстративны. Телеметрия отражает показания psutil.
