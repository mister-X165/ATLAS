import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core import ontology
from core.memory import query
from core.models import IncomingEvent
from core.ontology_ingest import save_claims
from core.orchestrator import handle
from tools import photos


class Pilot(unittest.IsolatedAsyncioTestCase):
    async def test_briefing_scope_citations_and_private(self):
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.dict(
                os.environ,
                {
                    "ATLAS_DB": str(Path(folder) / "atlas.sqlite"),
                },
            ),
        ):
            query("create virtual table chat using fts5(session,role,body)")
            query("create table audit(source,tool,args,result)")

            async def ask(text):
                return await handle(IncomingEvent(text=text, mode="private"))

            await ask("/case open Кейс")
            token = ontology.current_session.set("desktop.private.atlas")
            try:
                save_claims(
                    "local-run",
                    [
                        {
                            "claim": "Число заказов снизилось",
                            "quote": "Заказы снизились на 12% год к году.",
                            "url": "atlas:document/orders",
                            "status": "SUPPORTS",
                            "kind": "user",
                        }
                    ],
                )
            finally:
                ontology.current_session.reset(token)

            result = {
                "findings": [
                    {
                        "analysis": "Признаки снижения спроса требуют проверки.",
                        "sources": ["S1"],
                    },
                    {
                        "analysis": "Текст со ссылкой на несуществующий источник.",
                        "sources": ["S90"],
                    },
                ],
                "unknowns": [],
                "follow_up": [],
            }
            with (
                patch(
                    "core.briefing.structured_analysis", AsyncMock(return_value=result)
                ) as local,
                patch("tools.investigate.run", AsyncMock()) as public,
            ):
                self.assertIn(
                    "Private", (await ask("/briefing public Microsoft | MSFT")).text
                )
                public.assert_not_awaited()
                response = await ask("/briefing")
                self.assertIn("[S1]", response.text)
                self.assertNotIn("S90", response.text)
                self.assertEqual(local.await_count, 1)
                record = query("select id, status from briefing_runs")[0]
                self.assertEqual(record[1], "done")
                self.assertIn(
                    "local_analysis", (await ask("/briefing show " + record[0])).text
                )

    async def test_selected_catalog_and_provider_status(self):
        record = {"url": "https://example.com/item", "image": "https://example.com/img"}
        catalog = AsyncMock(return_value=[record])
        with (
            patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": ""}),
            patch.object(photos, "fetch_provider", catalog),
        ):
            result = await photos.find_detailed("London", "Openverse")
        self.assertEqual(result["items"], [record])
        self.assertEqual(result["sources"]["Brave Images"]["state"], "needs_key")
        self.assertEqual(result["sources"]["Wikimedia Commons"]["state"], "skipped")
        self.assertEqual(catalog.await_count, 1)
        self.assertFalse(photos.safe("https://127.0.0.1/file.jpg"))
