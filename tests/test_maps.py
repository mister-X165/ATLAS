import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from core.commands import route
from tools.maps import run


class MapTest(unittest.TestCase):
    def test_speech(self):
        for text in (
            "Привет, адлаз, открой карту Лондона.",
            "Открой карту Лондона",
            "Атлас, покажи на карте Лондона",
        ):
            self.assertEqual(route(text), "/map Лондона")
        self.assertEqual(route("Открой Блокнот."), "/win Открой Блокнот")
        self.assertEqual(route("Что значит открой карту?"), "Что значит открой карту?")

    def test_address(self):
        with patch("tools.maps.webbrowser.open_new_tab", return_value=True) as browser:
            run("Лондона")
            href = urlsplit(browser.call_args.args[0])
            self.assertEqual(parse_qs(href.query)["text"], ["Лондон"])
            self.assertEqual(href.hostname, "yandex.ru")
