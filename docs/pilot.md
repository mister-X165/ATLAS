# ATLAS · пилот для Windows

ATLAS объединяет поиск по открытым источникам, анализ локальных документов и ведение кейсов. Клиент работает в браузере на этом ПК. Для пилота предусмотрена установка Python в отдельное окружение. Данные и ключи моей установки в архив не входят.

## Запуск

1. Установите Python 3.10 и LM Studio с доступной командой `lms`. Откройте PowerShell в распакованной папке и запустите `powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1`. Скрипт устанавливает зависимости в `.venv`.
2. В LM Studio импортируйте совместимые локальные сборки Qwen 2.5 3B Instruct и Gemma 4 12B QAT. Сверьте их имена через `lms ls` и при необходимости обновите `model` и `advanced_model` в `config/config.yaml`. Веса моделей ставятся отдельно. Для голосовых и AR-функций действуют дополнительные требования из README.
3. Запустите `ATLAS.cmd`. Интерфейс доступен на `http://127.0.0.1:8765/`. Команда `/doctor` показывает доступность моделей и источников.

## Сценарий демонстрации

- В профиле **Analysis** введите `/case open Досье Microsoft`, затем `/background /briefing public Microsoft | MSFT | 2025`. Публичный этап использует введённое название и тикер. Следующий этап сводит материалы локальной моделью. Результат появится в `/jobs`, а журнал доступен через `/briefing runs` и `/briefing show ID`.
- Для исследования своих документов сначала загрузите файлы и выполните `/research вопрос | документ.pdf`. Затем запустите `/briefing фокус сводки`. Команда работает по материалам активного кейса. Она подходит и для Private, если кейс открыт в этом профиле.
- В **Геоцентре** откройте **Фото**, введите тему и при необходимости выберите источник. Авторы и правовой статус берутся из доступных полей каталога. Ссылка открывает исходную карточку объекта.
- Откройте панель кейса для проверки карты, хронологии и связей. Команды `/export_case json` и `/export_case docx` сохраняют копии материалов в рабочую папку. Отчёт агента доступен в панели кейса, в экспорте и через `/briefing show ID`.

## Доступы и режимы

Fast использует лёгкую локальную модель. Analysis использует Gemma 4 12B и выполняет генерацию локально. В этом режиме доступны явно запрошенные сетевые инструменты. Private отключает сетевые инструменты и облачную генерацию. Smart поддерживает отдельно настроенный облачный режим.

Для поиска по широкому веб-индексу укажите `BRAVE_SEARCH_API_KEY` в `config/.env`. Для архивов Europeana используйте `EUROPEANA_API_KEY`. Скопируйте `config/.env.example` в `config/.env` и заполните нужные значения. Эти запросы передают поставщикам введённую поисковую фразу. Ключ Brave требует доступа к Image Search. Для штатной работы через Europeana используйте тип ключа, подходящий вашему проекту. Результаты разных источников могут пересекаться, а недоступность одного источника отмечается отдельно.

Сборка рассчитана на одного оператора за ПК. Для корпоративного внедрения нужны отдельная настройка доступов и хранения, проверка рабочих источников и проверка требований заказчика на пилоте. Для переноса данных остановите ATLAS перед копированием `atlas.db` и выбранных файлов из `workspace`.

## Проверки для разработчиков

`.venv\Scripts\python.exe -m pytest -q` запускает автоматические тесты. Для браузерного теста используйте `.venv\Scripts\python.exe -m tests.integration` при запущенном LM Studio и установленном Chrome. Среда тестов отдельная от рабочей базы. Проверка распознавания лица требует отдельно установленных весов YuNet и SFace. Без них этот тест пропускается, а PIN проверяется отдельно.

- [Gemma 4](https://ai.google.dev/gemma/docs/core/model_card_4) и [структурированные ответы LM Studio](https://lmstudio.ai/docs/developer/openai-compat/structured-output).
- [Brave Image Search](https://api-dashboard.search.brave.com/documentation/services/image-search) и [Europeana Search API](https://europeana.atlassian.net/wiki/spaces/EF/pages/2385739812/Search).
- [AIC](https://api.artic.edu/docs/), [The Met](https://metmuseum.github.io/), [Library of Congress](https://www.loc.gov/apis/json-and-yaml).


## Поиск по открытым источникам

В Геоцентре кнопка «Поиск» открывает веб, новости, форумы, соцсети и научные публикации. Из чата доступны `/search Microsoft`, `/search news | Microsoft`, `/search forums | Python asyncio` и `/search social | photography`. Поисковые индексы поддерживают запросы с `site:example.com` в разделе «Веб».

Поиск фото использует архивы, индекс изображений Brave при наличии ключа и доступные превью новостных статей и публичных публикаций. Карточка фото сохраняет ссылку на публикацию. Сетевой поиск показывает ответ каждого источника, в том числе отсутствие совпадений, отказ доступа и исчерпание лимита.

Веб соединяет Bing RSS и Brave Web. Новости используют Google News RSS, Bing News RSS, GDELT, BBC, ТАСС, Brave News и отдельно настраиваемый API The Guardian. Форумы представлены Hacker News, Stack Overflow и Reddit через разрешённое приложение. Социальный поиск подключает Bluesky, Mastodon и поиск недавних публичных записей X через API. Mastodon ищет по хештегу в выдаче mastodon.social. Crossref возвращает метаданные научных публикаций.

Ключи `BRAVE_SEARCH_API_KEY`, `GUARDIAN_API_KEY`, `X_BEARER` и `REDDIT_READ_TOKEN` добавляются оператором в `config/.env`. Набор результатов ограничен опубликованными лентами, индексами и правами подключённых API. Поиск возвращает ссылки и превью. В закрытые группы, личные сообщения и платные материалы ATLAS автоматически не входит. При использовании найденных изображений сверяйте условия на странице источника.

- [Mastodon Hashtag Timeline](https://docs.joinmastodon.org/methods/timelines/#tag), [Hacker News Search](https://hn.algolia.com/api), [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/).
- [Brave News Search](https://api-dashboard.search.brave.com/documentation/services/news-search), [Guardian Open Platform](https://open-platform.theguardian.com/documentation/search), [GDELT DOC API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/).

Собственные источники подключайте в `public_search_feeds` файла `config/config.yaml`. Укажите `name`, опубликованный HTTPS-адрес `url` и раздел `kind` (например, `news` или `forums`). Поддерживаются RSS и Atom. Поиск проверяет записи, которые сейчас предоставляет лента, а при наличии превью включает их в результаты фото. К редиректам и внутренним адресам этот адаптер не обращается.
