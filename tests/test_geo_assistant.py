import asyncio
import os
import tempfile
import unittest
from unittest.mock import patch

from core import geoindex, memory, jobs
from core.models import IncomingEvent, OutgoingResponse
from core.orchestrator import handle, session

class GeoTests(unittest.TestCase):
    def test_news_places_and_person(self):
        cases=["В Москве и Париже прошли встречи", "Paris, Texas, United States", "Офис Владимира Зеленского сделал заявление", "Georgia governor announces election", "В Грузии прошли выборы"]
        items=geoindex.annotate([dict(title=s,source="test") for s in cases])
        self.assertEqual({x["name"] for x in items[0]["locations"]},{"Москва","Париж"})
        self.assertEqual(items[1]["locations"][0]["country"],"United States")
        self.assertFalse(items[2]["locations"])
        self.assertFalse(items[3]["locations"])
        self.assertIn("неизвестно",items[4]["locations"][0]["precision"])

class AssistantTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env=patch.dict(os.environ,{"ATLAS_DB":os.path.join(self.temp.name,"test.db")})
        self.env.start();self.addCleanup(self.env.stop)
        memory.query("create virtual table chat using fts5(session,role,body)")
        memory.query("create table audit(source,tool,args,result)")
        memory.query("create table user_facts(id integer primary key, fact text not null, created text default current_timestamp)")

    async def test_memory_deletion_needs_confirmation(self):
        def event(text):return IncomingEvent(text=text)
        self.assertIn("Запомнил",(await handle(event("/remember проект называется ATLAS"))).text)
        result=await handle(event("/forget 1"))
        self.assertTrue(result.confirmation)
        self.assertEqual(len(memory.query("select * from user_facts")),1)
        await handle(event("/no "+result.confirmation))
        self.assertEqual(len(memory.query("select * from user_facts")),1)
        result=await handle(event("/forget 1"))
        await handle(event("/yes "+result.confirmation))
        self.assertFalse(memory.query("select * from user_facts"))

    async def test_background_result_and_cancellation(self):
        e=IncomingEvent(text="/background /doctor")
        await handle(e)
        await asyncio.gather(*list(jobs.tasks.values()))
        self.assertIn("done",jobs.listing(session(e)))
        async def slow(*args,**kwargs):
            await asyncio.sleep(10)
            return OutgoingResponse(text="done")
        with patch("core.orchestrator.handle",slow):
            await jobs.start(e.model_copy(update={"text":"test"}))
            ident=next(iter(jobs.tasks))
            self.assertIn("Отмена",jobs.cancel(session(e),ident))
            await asyncio.gather(*list(jobs.tasks.values()),return_exceptions=True)
            self.assertIn("cancelled",jobs.listing(session(e)))

    async def test_recover_interrupted(self):
        jobs.init()
        memory.query("insert into assistant_jobs(id,session,request,status) values(?,?,?,?)", "abc","desktop.fast.atlas","test","running")
        jobs.recover()
        self.assertIn("interrupted",jobs.listing("desktop.fast.atlas"))
