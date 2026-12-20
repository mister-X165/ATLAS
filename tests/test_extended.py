import asyncio
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import cv2
import numpy as np

from core import guard, memory
from core.models import IncomingEvent
from core.orchestrator import handle
from interfaces import telegram
from scheduler.routines import completed
from tools import dev_vscode, export, plot, research, research_docs
from tools.registry import tools
from vision_ar import face_lock, owner
from vision_ar.marker_tracker import track


class Modules(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        old = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = str(self.root / "data.db")
        if old is None:
            self.addCleanup(os.environ.pop, "ATLAS_DB")
        else:
            self.addCleanup(os.environ.__setitem__, "ATLAS_DB", old)
        for change in [
            patch.object(guard, "root", self.root),
            patch.object(dev_vscode, "root", self.root),
        ]:
            change.start()
            self.addCleanup(change.stop)
        memory.query("create virtual table chat using fts5(session,role,body)")
        memory.query("create table audit(source,tool,args,result)")

    async def test_files(self):
        for ext in ["docx", "md", "json", "csv"]:
            export.run("report." + ext + "\nРезультат")
            self.assertIn("Результат", research_docs.extract("report." + ext))
        from pypdf import PdfWriter

        pdf = PdfWriter()
        pdf.add_blank_page(width=210, height=297)
        pdf.write(self.root / "blank.pdf")
        self.assertEqual(research_docs.extract("blank.pdf"), "")
        (self.root / "series.csv").write_text("x,y\na,1\nb,2", "utf8")
        plot.run("series.csv | x | y | graph.png")
        self.assertTrue((self.root / "graph.png").read_bytes().startswith(b"\x89PNG"))

    async def test_git(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        for cmd in ["status", "diff", "test", "lint", "build", "branch atlas-check"]:
            result = await dev_vscode.run(cmd)
            self.assertIn("завершения 0", result)
        self.assertTrue(dev_vscode.editor().exists())

    async def test_private(self):
        for name in [
            "news","study",
            "http",
            "reader",
            "weather",
            "map",
            "papers",
            "pdf",
            "publish",
            "x",
            "telegram",
            "draft",
            "browse",
            "search",
            "web",
        ]:
            result = await handle(
                IncomingEvent(text="/" + name + " test", mode="private")
            )
            self.assertIn("Private", result.text)

    async def test_memory(self):
        result = await handle(IncomingEvent(text="/write отчёт.md\nпроверка\n"))
        self.assertFalse(result.confirmation)
        self.assertEqual((self.root / "отчёт.md").read_text("utf8"), "проверка\n")
        self.assertIn("проверка", memory.recall("desktop.fast.atlas", "проверка"))
        self.assertEqual(memory.recall("desktop.private.atlas", "проверка"), "")

    async def test_once(self):
        job = dict(at="2026-12-18", text="hello")
        self.assertFalse(completed(job))
        self.assertTrue(completed(job, True))
        self.assertTrue(completed(job))

    async def test_research(self):
        with patch.object(
            research,
            "answer",
            AsyncMock(side_effect=["план", "анализ", "«цитата» [2] «нет» [1] [4]"]),
        ):
            report = await research.investigate("тема", {"2": ("doc", "цитата")})
            self.assertIn("«цитата» [1]", report)
            self.assertEqual(report.count("[?]"), 2)
            self.assertEqual(memory.query("select body from sources"), [("цитата",)])

    async def test_mock_telegram(self):
        messages = [
            dict(
                update_id=i,
                message={"from": {"id": i}, "chat": {"id": i}, "text": "/status"},
            )
            for i in (1, 2)
        ]
        api = AsyncMock(side_effect=[messages, {}, asyncio.CancelledError()])
        with (
            patch.object(telegram, "os") as environment,
            patch.object(telegram, "api", api),
        ):
            environment.environ = {"TELEGRAM_OWNER": "2"}
            with self.assertRaises(asyncio.CancelledError):
                await telegram.poll()
            self.assertEqual(api.await_args_list[1].kwargs["chat_id"], 2)

    async def test_x(self):
        mock = AsyncMock(return_value="ok")
        with patch.dict(tools["publish"], run=mock):
            request = await handle(IncomingEvent(text="/publish example"))
            self.assertFalse(request.confirmation)
            mock.assert_awaited_once()

    async def test_owner_pin(self):
        with patch.object(face_lock, "file", self.root / "pin.key"):
            face_lock.save("123456")
            self.assertTrue(face_lock.verify("123456"))
            self.assertFalse(face_lock.verify("123457"))

    async def test_owner_face_models(self):
        required = ("face_detection_yunet.onnx", "face_recognition_sface.onnx")
        if not all((Path("weights") / name).is_file() for name in required):
            self.skipTest("Optional YuNet and SFace weights are not installed")
        self.assertIsNone(
            owner.sample(*owner.models(), np.zeros((480, 640, 3), np.uint8))
        )

    async def test_marker(self):
        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        img = np.full((480, 640), 255, np.uint8)
        img[140:340, 220:420] = cv2.aruco.generateImageMarker(dictionary, 7, 200)
        corners, ids, _ = cv2.aruco.ArucoDetector(dictionary).detectMarkers(img)
        marker = track(corners, ids)[0]
        self.assertEqual(marker["id"], 7)
        self.assertTrue(np.isfinite(marker["top"]).all())
        self.assertGreater(marker["translation"][2], 0)

    async def test_cancel(self):
        import sys

        import psutil

        pid = self.root / "pid.txt"
        task = asyncio.create_task(
            dev_vscode.process(
                [
                    sys.executable,
                    "-c",
                    "import os,time;open('pid.txt','w').write(str(os.getpid()));time.sleep(90)",
                ]
            )
        )
        for _ in range(100):
            if pid.exists() and pid.stat().st_size:
                break
            await asyncio.sleep(0.05)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(psutil.pid_exists(int(pid.read_text())))
