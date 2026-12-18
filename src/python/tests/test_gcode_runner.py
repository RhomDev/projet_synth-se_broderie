"""Tests d'exécution ligne par ligne avec attente d'acquittement (ok) et fin de mouvement."""
import time
import unittest

from PySide6.QtCore import QCoreApplication

from communication.link import MachineLink
from communication.simulator import SimulatedMachine
from machine.config import AppConfig
from machine.gcode import parse_gcode
from machine.gcode_runner import GcodeRunner
from machine.motion import MotionController
from machine.state import MachineModel


_app = QCoreApplication.instance() or QCoreApplication([])


def pump_until(predicate, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        _app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class GcodeRunnerIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.cfg = AppConfig()
        self.cfg.x.travel_mm = 300.0
        self.cfg.y.travel_mm = 200.0
        self.cfg.manual.speed_mm_s = 200.0
        self.cfg.manual.accel_mm_s2 = 10_000.0
        self.sim = SimulatedMachine(travel_mm=(300.0, 200.0), start_mm=(5.0, 5.0), steps_per_mm=80.0)
        self.sim.set_sewing_rpm(600)
        self.model = MachineModel(stale_after_s=1.0)
        self.ctrl = MotionController(self.model, self.cfg)
        self.runner = GcodeRunner(self.ctrl, self.model)
        self.link = MachineLink(self.sim, poll_hz=50.0, reply_timeout=0.3)
        self.link.status_received.connect(self.model.update_status)
        self.link.status_received.connect(self.ctrl.on_status)
        self.link.status_received.connect(self.runner.on_status)
        self.link.state_changed.connect(lambda st: self.model.set_link_state(st, self.link.protocol))
        self.ctrl.attach(self.link)
        self.link.start()
        self.assertTrue(pump_until(lambda: self.model.connected and self.model.status is not None))

    def tearDown(self):
        self.ctrl.stop()
        self.link.shutdown()
        self.link.wait(2000)

    def test_line_by_line_execution_with_pause_and_resume(self):
        prog = parse_gcode(
            "G28\n"
            "M3\n"
            "G1 X10 Y10 F3000\n"
            "M6 T2 (Fil rouge)\n"
            "G1 X20 Y15 F3000\n"
            "M5\n"
            "M30\n"
        )
        self.assertTrue(prog.valid)
        pauses = []
        done = []
        self.runner.pause_requested.connect(pauses.append)
        self.runner.finished.connect(lambda lvl, msg: done.append((lvl, msg)))

        self.assertTrue(self.runner.start(prog))
        self.assertTrue(pump_until(lambda: self.runner.state == "paused", timeout_s=5.0))
        self.assertEqual(len(pauses), 1)
        self.assertFalse(self.sim.relay_on)  # coupé pendant la pause
        self.assertAlmostEqual(self.model.status.x / 80.0, 10.0, delta=0.1)

        self.runner.resume()
        self.assertTrue(pump_until(lambda: len(done) == 1, timeout_s=5.0))
        self.assertEqual(done[0][0], "info")
        self.assertAlmostEqual(self.model.status.x / 80.0, 20.0, delta=0.1)
        self.assertAlmostEqual(self.model.status.y / 80.0, 15.0, delta=0.1)
        self.assertFalse(self.sim.relay_on)


if __name__ == "__main__":
    unittest.main()
