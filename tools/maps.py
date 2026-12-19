import webbrowser
from urllib.parse import urlencode

TOOL = dict(
    name="map",
    risk="execute_cmd",
    keys="карту карта карте",
    help="город или адрес для поиска на Яндекс Картах",
)


def link(args):
    place = args.strip().rstrip(".,!?")
    if not place:
        raise ValueError("Укажите город или адрес")
    common = {
        "лондона": "Лондон",
        "москвы": "Москва",
        "санкт-петербурга": "Санкт-Петербург",
        "парижа": "Париж",
        "берлина": "Берлин",
        "нью-йорка": "Нью-Йорк",
    }
    return "https://yandex.ru/maps/?" + urlencode(
        {"text": common.get(place.casefold(), place)}
    )


def preview(args):
    return "Открыть Яндекс Карты в браузере · " + args + "\n" + link(args)


def run(args):
    url = link(args)
    return (
        "Карта открыта в браузере\n"
        if webbrowser.open_new_tab(url)
        else "Ссылка на карту\n"
    ) + url
