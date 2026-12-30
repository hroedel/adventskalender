import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ledapp import create_app, leds
from ledapp.store import InputError, NotFound, Store


class LedSignal(unittest.TestCase):
    def payload(self, *args):
        n = len(leds.RESET)
        return "".join(f"{b:08b}" for b in leds.encode(*args)[n:-n])

    def test_bits_and_grb_order(self):
        want = "".join("1100" if b == "1" else "1000" for b in "10100101" + "00000000" + "11111111")
        self.assertEqual(self.payload([(0x00, 0xA5, 0xFF)], "GRB"), want)

    def test_rgbw_uses_white_led_last(self):
        channels, _ = leds.to_channels([(255, 255, 255)], True, 100, 1500)
        self.assertEqual(channels, [(0, 0, 0, 255)])
        self.assertEqual(self.payload(channels, "GRB"), "1000" * 24 + "1100" * 8)

    def test_current_limit(self):
        for rgbw in (True, False):
            _, ma = leds.to_channels([(255, 255, 255)] * 300, rgbw, 100, 1500)
            self.assertTrue(1000 < ma <= 1500, ma)

    def test_too_small_buffer_is_reported(self):
        out = leds.SpiOutput.__new__(leds.SpiOutput)
        out.bufsiz = 100
        with self.assertRaisesRegex(RuntimeError, "SPI-Puffer"):
            out.write(bytes(101))


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "neu" / "leds.sqlite3"

    def colors(self, store):
        return [led["color"] for led in store.strip()]


class Groups(Base):
    def setUp(self):
        super().setUp()
        self.s = Store(self.path)
        self.s.configure(6, False, "GRB", 1500)
        self.a = self.s.create_group("Links", "#ff0000")
        self.b = self.s.create_group("Rechts", "#0000ff")

    def test_third_led_of_group_gets_own_color(self):
        self.s.set_members(self.a, [2, 4, 5, 6])
        third = self.s.group(self.a)["leds"][2]
        self.assertEqual(third["number"], 5)
        self.s.set_led_color(self.a, third["number"], "#00FF00")
        self.assertEqual(self.colors(self.s), [None, "#ff0000", None, "#ff0000", "#00ff00", "#ff0000"])
        self.s.set_group_color(self.a, "#ffffff")
        self.assertEqual(self.colors(self.s)[3:], ["#ffffff", "#00ff00", "#ffffff"])
        self.s.set_led_color(self.a, 5, None)
        self.assertEqual(self.colors(self.s)[4], "#ffffff")

    def test_moving_led_drops_own_color_but_keeping_it_does_not(self):
        self.s.set_members(self.a, [1, 2])
        self.s.set_led_color(self.a, 1, "#00ff00")
        self.s.set_led_color(self.a, 2, "#00ff00")
        self.s.set_members(self.a, [1, 2, 3])
        self.assertEqual(self.colors(self.s)[:3], ["#00ff00", "#00ff00", "#ff0000"])
        self.s.add_range(self.b, 2, 4)
        self.assertEqual(self.colors(self.s)[:4], ["#00ff00", "#0000ff", "#0000ff", "#0000ff"])
        self.assertEqual([led["number"] for led in self.s.group(self.a)["leds"]], [1])

    def test_delete_group_frees_leds(self):
        self.s.set_members(self.a, [1])
        self.s.delete_group(self.a)
        self.assertEqual(self.colors(self.s), [None] * 6)

    def test_groups_switch_independently_and_keep_colors(self):
        self.s.set_members(self.a, [1])
        self.s.set_members(self.b, [2])
        self.s.set_led_color(self.a, 1, "#00ff00")
        self.s.set_group_power(self.a, False)
        self.assertEqual([led["power"] for led in self.s.strip()], [0, 1, 0, 0, 0, 0])
        self.s.set_all_power(False)
        self.assertFalse(any(led["power"] for led in self.s.strip()))
        self.s.set_group_power(self.a, True)
        self.assertEqual((self.s.strip()[0]["power"], self.colors(self.s)[0]), (1, "#00ff00"))

    def test_led_of_other_group_cannot_be_changed(self):
        self.s.set_members(self.a, [1])
        with self.assertRaises(NotFound):
            self.s.set_led_color(self.b, 1, "#ffffff")

    def test_shorter_strip_remembers_leds(self):
        self.s.set_members(self.a, [1, 6])
        self.s.configure(3, False, "GRB", 1500)
        self.s.set_members(self.a, [2])
        self.s.configure(6, False, "GRB", 1500)
        self.assertEqual([led["number"] for led in self.s.group(self.a)["leds"]], [2, 6])

    def test_bad_input_is_rejected_completely(self):
        for call in (
            lambda: self.s.create_group("links", "#ffffff"), lambda: self.s.create_group("  ", "#ffffff"),
            lambda: self.s.create_group("x", "red"), lambda: self.s.set_members(self.a, [1, 7]),
            lambda: self.s.add_range(self.a, 3, 2), lambda: self.s.set_brightness("101"),
            lambda: self.s.set_brightness(None), lambda: self.s.configure(0, False, "GRB", 1500),
        ):
            with self.assertRaises(InputError):
                call()
        self.assertEqual(self.colors(self.s), [None] * 6)
        self.assertEqual(len(self.s.groups()), 2)

    def test_data_survives_restart(self):
        self.s.set_members(self.a, [1])
        self.assertEqual(self.colors(Store(self.path))[0], "#ff0000")


class Web(Base):
    def setUp(self):
        super().setUp()
        self.app = create_app(self.path, leds.SimulatedOutput())
        self.c = self.app.test_client()

    def test_whole_flow(self):
        r = self.c.post("/groups", data={"name": "<b>Baum</b>", "color": "#ff0000"})
        self.assertEqual((r.status_code, r.location), (302, "/groups/1"))
        self.c.post("/groups/1/members", data={"led": ["3", "7", "9"]})
        self.assertEqual(self.c.post("/groups/1/leds/9/color", data={"color": "#00ff00"}).status_code, 302)
        page = self.c.get("/groups/1").text
        self.assertIn("3. LED", page)
        self.assertIn("&lt;b&gt;Baum&lt;/b&gt;", page)
        self.assertEqual(self.app.store.strip()[8]["color"], "#00ff00")
        for path in ("/", "/settings"):
            self.assertEqual(self.c.get(path).status_code, 200)

    def test_errors(self):
        self.assertEqual(self.c.get("/groups/99").status_code, 404)
        self.assertEqual(self.c.get(f"/groups/{10**30}").status_code, 404)
        self.assertEqual(self.c.post("/groups/99/members").status_code, 404)
        self.assertEqual(self.c.post("/groups", data={}).status_code, 400)
        self.assertEqual(self.c.post("/power", headers={"Origin": "http://evil.example"}).status_code, 403)
        self.assertEqual(self.c.post("/power", data={"power": "1"}, headers={"Origin": "http://localhost"}).status_code, 302)

    def test_renderer_outputs_changes_and_goes_dark(self):
        r = self.app.renderer
        r.start()
        self.c.post("/groups", data={"name": "A", "color": "#ffffff"})
        self.c.post("/groups/1/members", data={"led": ["1"]})
        self.c.post("/brightness", data={"brightness": "100"})
        time.sleep(0.3)
        n = len(leds.RESET)
        self.assertEqual(r.output.last[n:n + 13], b"\xcc" * 12 + b"\x88")
        self.c.post("/groups/1/power", data={"power": "0"})
        time.sleep(0.2)
        self.assertEqual(r.output.last[n:n + 12], b"\x88" * 12)
        self.c.post("/groups/1/power", data={"power": "1"})
        time.sleep(0.2)
        self.assertEqual(r.output.last[n:n + 12], b"\xcc" * 12)
        r.stop()
        self.assertEqual(set(r.output.last), {0, 0x88})

    def test_output_error_is_shown(self):
        def fail(_):
            raise RuntimeError("kaputt")
        self.app.renderer.output.write = fail
        self.app.renderer._send(b"")
        self.assertIn("kaputt", self.c.get("/").text)


if __name__ == "__main__":
    unittest.main()
