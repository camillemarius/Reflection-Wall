import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from app.driver.chatbot import localAPI, quote_ai


class FakeOllama(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, messages, status=200):
        self.send_response(status)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for message in messages:
            data = json.dumps(message).encode() + b"\n"
            self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
            self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n")

    def do_GET(self):
        self._send([{"models": [{"name": "llama3.1:8b"}, {"name": "eigenes:latest"}]}])

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, body))
        if self.server.hang is not None:
            self.server.hang.wait(10)
            self.close_connection = True
            return
        self._send(self.server.answer, self.server.status)


ANSWER = [{"message": {"content": "Mut "}}, {"message": {"content": "ist leise"}},
          {"message": {"content": ""}, "done": True, "eval_count": 5, "eval_duration": 2000000000}]


class LocalAITest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        self.server.seen, self.server.answer = [], ANSWER
        self.server.status, self.server.hang = 200, None
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        for patch in (mock.patch.object(localAPI, "PORT", self.server.server_port),
                      mock.patch.object(localAPI, "RETRY_S", 0.01),
                      mock.patch.dict(os.environ, {"ZITAT_MODELL": ""})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_answer_and_progress(self):
        seen = []
        answer = localAPI.write_to_ai("Hallo", progress=lambda *a: seen.append(a))
        self.assertEqual(answer, "Mut ist leise")
        self.assertEqual(seen, [(1, None), (2, None), (5, 2.0)])
        path, body = self.server.seen[0]
        self.assertEqual((path, body["model"], body["think"]), ("/api/chat", "llama3.1:8b", False))
        self.assertEqual(body["messages"], [{"role": "user", "content": "Hallo"}])

    def test_errors_look_like_groq(self):
        self.server.answer = [{"message": {"content": " "}, "done": True}]
        self.assertEqual(localAPI.write_to_ai("x"), "Leere Antwort")
        with self.assertLogs(localAPI.log, "ERROR"):
            self.server.answer = ANSWER[:1]  # ohne done: abgebrochen
            self.assertTrue(localAPI.write_to_ai("x").startswith("Fehler"))
            self.server.status = 404
            self.assertTrue(localAPI.write_to_ai("x").startswith("Fehler"))
            with mock.patch.object(localAPI, "PORT", 1):
                self.assertTrue(localAPI.write_to_ai("x").startswith("Fehler"))

    def test_cancel_and_timeout_end_a_waiting_request(self):
        self.server.hang = threading.Event()
        self.addCleanup(self.server.hang.set)
        cancel = threading.Event()
        threading.Timer(0.3, cancel.set).start()
        for kwargs in ({"cancel": cancel}, {"timeout_s": 0.3}):
            with self.subTest(kwargs=list(kwargs)):
                start = time.monotonic()
                self.assertTrue(localAPI.write_to_ai("x", **kwargs).startswith("Fehler"))
                self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(len(self.server.seen), 2)  # nach dem Abbruch kein zweiter Versuch

    def test_load_unload_and_ready(self):
        self.server.answer = [{"done": True}]
        localAPI.load()
        localAPI.unload()
        self.assertEqual([b["keep_alive"] for _, b in self.server.seen], [localAPI.KEEP_ALIVE, 0])
        self.assertTrue(localAPI.wait_until_ready(1))
        with mock.patch.dict(os.environ, {"ZITAT_MODELL": "eigenes"}):
            self.assertTrue(localAPI.wait_until_ready(1))
        with self.assertLogs(localAPI.log, "ERROR"), \
                mock.patch.dict(os.environ, {"ZITAT_MODELL": "fehlt:1b"}):
            self.assertFalse(localAPI.wait_until_ready(1))
        with self.assertLogs(localAPI.log, "ERROR"), mock.patch.object(localAPI, "PORT", 1):
            self.assertFalse(localAPI.wait_until_ready(0.05))

    def test_load_tries_twice(self):
        exchange = mock.Mock(side_effect=[RuntimeError("Ollama 500: timed out"), None])
        with mock.patch.object(localAPI, "_exchange", exchange),                 self.assertLogs(localAPI.log, "WARNING"):
            localAPI.load()
        self.assertEqual(exchange.call_count, 2)
        exchange = mock.Mock(side_effect=RuntimeError("Ollama 404"))
        with mock.patch.object(localAPI, "_exchange", exchange),                 self.assertLogs(localAPI.log, "WARNING"), self.assertRaises(RuntimeError):
            localAPI.load()

    def test_switch(self):
        for value, local in (("", True), ("lokal", True), ("unbekannt", True), (" GROQ ", False)):
            with mock.patch.dict(os.environ, {"ZITAT_KI": value}):
                self.assertEqual(quote_ai.is_local(), local, value)


if __name__ == "__main__":
    unittest.main()
