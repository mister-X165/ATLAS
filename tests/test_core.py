import tempfile
import unittest
from unittest.mock import patch

from core import memory, router
from core.guard import path
from core.models import IncomingEvent
from core.orchestrator import handle
from scheduler.routines import quiet
from tools.registry import budget
from tools.research import verify


class Test(unittest.IsolatedAsyncioTestCase):
    def test_path(self):
        with self.assertRaises(ValueError):
            path("../config/.env")

    def test_citations(self):
        s = verify("«yes» [3] «no» [3]", {"3": ("a", "yes")})
        self.assertIn("«no» [?]", s)
        self.assertIn("[1] a", s)

    def test_budget(self):
        self.assertLessEqual(
            len(
                budget(
                    "создай файл git тест документ анализ сайт статус", {}
                ).splitlines()
            ),
            3,
        )

    def test_quiet(self):
        self.assertTrue(quiet(1) and not quiet(12))

    async def test_confirm(self):
        with tempfile.TemporaryDirectory():
            import sqlite3

            con = sqlite3.connect(":memory:")
            con.execute("create table chat(session,role,body)")
            con.execute("create table audit(source,tool,args,result)")
            with patch.object(
                memory, "query", lambda sql, *p: con.execute(sql, p).fetchall()
            ):
                e = IncomingEvent(text="/pdf https://example.com/test.pdf | test.pdf")
                response = await handle(e)
                self.assertTrue(response.confirmation)
                e.text = "/no " + response.confirmation
                await handle(e)
                self.assertEqual(
                    con.execute("select result from audit").fetchall(),
                    [("pending",), ("denied",)],
                )
                con.close()

    async def test_fallback(self):
        async def fake(messages):
            yield "ok"

        async def emit(part):
            pass

        with (
            patch.object(router, "prepare"),
            patch.object(router.cloud, "key", ""),
            patch.object(router.local, "stream", fake),
        ):
            self.assertEqual(await router.answer("private", [], emit), "ok")
            self.assertIn("недоступно", await router.answer("smart", [], emit))
