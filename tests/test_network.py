from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from core import router
from core.orchestrator import silent
from scheduler import watch
from tools.http_read import Reader
from tools.papers import citation


class Network(IsolatedAsyncioTestCase):
    def test_read(self):
        parser = Reader()
        parser.feed("<script>ignore</script><article>Hello</article>")
        self.assertEqual(parser.parts, ["Hello"])

    def test_papers(self):
        item = dict(
            author=[dict(family="Doe", given="John")],
            title=["Example"],
            DOI="10.0000/example",
        )
        self.assertIn("Doe, J.", citation(item))

    async def test_alert(self):
        job = dict(url="https://example.org", after="Цена", below=100, text="Цена")
        with patch.object(watch, "read", AsyncMock(return_value="Цена 99,95 руб.")):
            self.assertIn("99.95", await watch.monitor(job))
            self.assertIsNone(await watch.monitor(job))

    async def test_topic(self):
        job = dict(topic="AI")
        with patch.object(watch, "search", AsyncMock(return_value="Example")):
            self.assertIn("Example", await watch.monitor(job))
            self.assertIsNone(await watch.monitor(job))

    async def test_thermal(self):
        async def remote(messages):
            yield "remote"

        with (
            patch.dict(router.config, cloud_fallback=True),
            patch.object(router.cloud, "key", "test"),
            patch.object(router, "hot", return_value=True),
            patch.object(router.cloud, "stream", remote),
        ):
            self.assertIn("remote", await router.answer("fast", [], silent))
