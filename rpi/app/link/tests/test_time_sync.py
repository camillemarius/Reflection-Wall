import concurrent.futures
import unittest

from app.link.codec import Message
from app.link.pi_link import LinkBusy
from app.link.time_sync import send_time
from app.ui.app_host import StopSignal


class Link:
    def __init__(self, answers):
        self.answers, self.sent = list(answers), []

    def request(self, command, data=""):
        answer = self.answers.pop(0)
        if answer == "busy":
            raise LinkBusy()
        self.sent.append((command, data))
        future = concurrent.futures.Future()
        future.set_result(answer)
        return future


def run(link, synced=lambda: True, **kw):
    return send_time(link, StopSignal(), synced=synced, now=lambda: 1796493600.7,
                     sleep=lambda s: None, **kw)


class SendTimeTest(unittest.TestCase):
    def test_sends_utc_seconds_and_reports_ok(self):
        link = Link(["busy", Message(1, "OK")])
        self.assertEqual(run(link), "ok")
        self.assertEqual(link.sent, [("TIME", "1796493600")])

    def test_old_firmware_is_harmless(self):
        self.assertEqual(run(Link([Message(1, "ERROR", "UNKNOWN")])), "alt")

    def test_waits_for_ntp_and_gives_up(self):
        clock = [0.0]

        def mono():
            clock[0] += 60
            return clock[0]
        link = Link([])
        self.assertEqual(run(link, synced=lambda: False, monotonic=mono), "fehler")
        self.assertEqual(link.sent, [])

    def test_stop(self):
        stop = StopSignal()
        stop.set("shutdown")
        self.assertEqual(send_time(Link([]), stop, synced=lambda: False, sleep=lambda s: None), "aus")


if __name__ == "__main__":
    unittest.main()
