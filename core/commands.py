import re


def route(text):
    if text.startswith("/"):
        return text
    if re.search(
        r"рынк[аеу].*(акци|компани)|ситуаци.*(акци|компани)|исследуй.*(компани|рынок)",
        text,
        re.I,
    ):
        return "/investigate " + text
    clean = re.sub(
        r"^(?:(?:привет|эй|атлас|адлаз|атлаз|atlas|пожалуйста)[,!.\s]+)+",
        "",
        text,
        flags=re.I,
    ).rstrip(".,!? ")
    if re.fullmatch(r"(?:сформулируй|предложи|сгенерируй) (?:конкурирующие )?гипотезы", clean, re.I):
        return "/hypotheses generate"
    remembered = re.fullmatch(r"запомни(?:,| что)?\s+(.+)", clean, re.I)
    if remembered:
        return "/remember " + remembered[1]
    if clean.lower() in ("что ты помнишь", "покажи память", "моя память"):
        return "/memories"
    if clean.lower() in ("проверь систему", "диагностика системы"):
        return "/doctor"
    news = re.fullmatch(
        r"(?:(?:покажи|найди|прочитай)\s+)?(?:последние |свежие )?новости(?: (?:про |о |по теме )?(.+))?",
        clean,
        re.I,
    )
    if news:
        return "/news " + (news[1] or "")
    coords = re.fullmatch(r"(?:покажи )?координаты (.+)", clean, re.I)
    if coords:
        return "/geo " + coords[1]
    place = re.fullmatch(
        r"(?:открой|покажи|найди)\s+(?:карту|на карте)\s+(?:города\s+)?(.+)",
        clean,
        re.I,
    )
    if place:
        return "/map " + place[1]
    page = re.fullmatch(r"открой\s+(https://\S+)", clean, re.I)
    if page:
        return "/reader " + page[1]
    if re.match(r"^(открой|сверни|разверни|закрепи|открепи|перенеси) ", clean, re.I):
        return "/win " + clean
    if clean.lower() in ("статус", "нагрузка", "состояние системы"):
        return "/status"
    return text
