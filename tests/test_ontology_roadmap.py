import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from core import ontology
from core.desk import request
from core.graph_analytics import find_paths, get_lineage
from core.memory import query
from core.models import IncomingEvent
from core.ontology_ingest import save_claims, save_graph
from core.orchestrator import handle
from scheduler import entity_watch


class Roadmap(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(
            "os.environ", {"ATLAS_DB": str(Path(temp.name) / "fixture.sqlite")}
        )
        env.start()
        self.addCleanup(env.stop)
        query("create virtual table chat using fts5(session,role,body)")
        query("create table audit(source,tool,args,result)")

    async def chat(self, text, mode="fast"):
        return await handle(IncomingEvent(text=text, mode=mode))

    async def test_case_ingest_temporal_and_confirmation(self):
        await self.chat("/case open Пример")
        token = ontology.current_session.set("desktop.fast.atlas")
        try:
            save_graph(
                {
                    "nodes": [
                        {
                            "id": "Q2283",
                            "label": "Microsoft",
                            "url": "https://www.wikidata.org/wiki/Q2283",
                        },
                        {
                            "id": "Q1",
                            "label": "Example Holding",
                            "url": "https://example.org",
                        },
                    ],
                    "edges": [
                        {
                            "source": "Q2283",
                            "target": "Q1",
                            "property": "P127",
                            "relation": "владелец",
                            "qualifiers": {
                                "start": ["+2000-00-00T00:00:00Z"],
                                "end": ["+2010-00-00T00:00:00Z"],
                            },
                            "semantic_status": "SUPPORTS",
                            "evidence": "Source sentence",
                            "evidence_url": "https://example.org",
                        }
                    ],
                }
            )
            ident = save_claims(
                "run-example",
                [
                    {
                        "claim": "Тестируемое утверждение",
                        "status": "CONTRADICTS",
                        "url": "https://example.org",
                        "quote": "Source sentence",
                    }
                ],
                ["wikidata:Q2283"],
            )[0]
        finally:
            ontology.current_session.reset(token)
        self.assertEqual(
            (await get_lineage(ident))[0]["evidence"][0]["run_id"], "run-example"
        )
        self.assertEqual(
            find_paths("wikidata:Q2283", "wikidata:Q1"),
            [["wikidata:Q2283", "wikidata:Q1"]],
        )
        current = await request({"op": "case", "as_of": "2020-01-01"})
        self.assertEqual(current["edges"], [])
        historical = await request({"op": "case", "as_of": "2005-01-01"})
        self.assertEqual(len(historical["edges"]), 1)
        self.assertIsNone(await request({"op": "case", "mode": "private"}))
        self.assertIn(ident, (await self.chat("/contradictions")).text)
        self.assertIn(
            "Заметка", (await self.chat("/case note запись для проверки")).text
        )
        self.assertIn("запись", (await self.chat("/recall проверки")).text)
        result = await self.chat("/case close")
        self.assertTrue(result.confirmation)
        self.assertIsNotNone(await request({"op": "case"}))
        await self.chat("/yes " + result.confirmation)
        self.assertIsNone(await request({"op": "case"}))

    async def test_monitor_baseline_and_private(self):
        await ontology.upsert_entity("Example", "organization", wikidata_id="Q100")
        spec = {"entity_id": "wikidata:Q100", "checks": ["news"]}
        check = AsyncMock(
            side_effect=[
                {},
                {
                    "https://example.org": {
                        "label": "Example release",
                        "url": "https://example.org",
                    }
                },
            ]
        )
        with patch.dict(entity_watch.CHECKS, {"news": check}):
            self.assertEqual(
                await entity_watch.monitor(dict(spec, profile="private")), ""
            )
            self.assertEqual(await entity_watch.monitor(spec), "")
            self.assertIn("Example release", await entity_watch.monitor(spec))
        self.assertEqual(check.await_count, 2)
        self.assertEqual(query("select status from claims"), [("UNKNOWN",)])

    async def test_model_hypotheses_reference_only_case_claims(self):
        await self.chat("/case open Тест гипотез")
        token = ontology.current_session.set("desktop.fast.atlas")
        try:
            ident = save_claims("run", [{"claim": "Наблюдение", "status": "SUPPORTS"}])[
                0
            ]
        finally:
            ontology.current_session.reset(token)
        raw = (
            '[{statement: "Гипотеза про statement: в строке", for_ids: ["'
            + ident
            + '", "invented"], against_ids: []},'
            '{statement: "Вторая проверяемая версия события", for_ids: [], against_ids: []},'
            '{statement: "Третья проверяемая версия события", for_ids: [], against_ids: []}]'
        )
        with patch("core.router.answer", AsyncMock(return_value=raw)):
            result = await self.chat("/hypotheses generate")
        self.assertIn("active", result.text)
        graph = await request({"op": "case"})
        self.assertEqual(graph["hypotheses"][0]["for_ids"], [ident])
        self.assertIn("statement: в строке", graph["hypotheses"][0]["statement"])
