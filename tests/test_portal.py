"""공공데이터포털 접속이 응답 도중 끊길 때 (2026-12-14~16 실제로 겪은 일) — 가짜 서버로 시험."""

import json
import socketserver
import sys
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "collector"))

import gokr  # noqa: E402
import marketcap as MC  # noqa: E402

ITEMS = [{"basDt": "20261216", "srtnCd": f"{i:06d}", "mrktTotAmt": str((i + 1) * 100_000_000)} for i in range(450)]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        rows, page = int(q["numOfRows"]), int(q["pageNo"])
        if rows >= 1000:  # 큰 요청은 응답 없이 끊음
            self.close_connection = True
            self.connection.close()
            return
        part = ITEMS[(page - 1) * rows: page * rows]
        body = json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": len(ITEMS), "items": {"item": part}}}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class PortalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/x"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self._sleep, self._api = gokr.time.sleep, MC.API
        gokr.time.sleep = MC.time.sleep = lambda s: None
        MC.API = self.url

    def tearDown(self):
        gokr.time.sleep = MC.time.sleep = self._sleep
        MC.API = self._api

    def test_dropped_connection_is_portal_error(self):
        with self.assertRaises(gokr.PortalError) as cm:
            gokr.fetch(self.url + "?numOfRows=1000&pageNo=1", tries=2)
        self.assertIn("접속 실패", str(cm.exception))

    def test_market_cap_falls_back_to_small_pages(self):
        import datetime as dt
        d, caps = MC.MarketCap("가상키").latest(dt.date(2026, 12, 17))
        self.assertEqual(d, "20261216")
        self.assertEqual(len(caps), 450)  # 200건씩 3쪽
        self.assertEqual(caps["000000"], 1)


if __name__ == "__main__":
    unittest.main()
