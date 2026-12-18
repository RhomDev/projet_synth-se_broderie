"""Moteur de couture : relais sur PD2 (D19), commande M140, champ « ac » de M111."""
import unittest

from PySide6.QtCore import QCoreApplication

from communication import protocol as p
from communication.link import LinkState
from communication.simulator import SimulatedMachine
from machine.config import AppConfig
from machine.motion import MotionController
from machine.safety import can_start_sewing
from machine.state import MachineModel, MachineState
from tests.test_simulator import FakeClock, send, status

_app = QCoreApplication.instance() or QCoreApplication([])


def make_status(ac=None, alarms=p.Alarm.NONE, t_ms=1):
    return p.MachineStatus(t_ms=t_ms, x=0, y=0, vx=0, vy=0, endstops=p.Endstops(), window_open=False,
                           manual_mode=True, homed_x=True, homed_y=True, moving_x=False, moving_y=False,
                           alarms=alarms, window_us=0, sewing_motor=ac)


class ProtocolTest(unittest.TestCase):
    def test_encoding(self):
        self.assertEqual(p.set_sewing_motor(True).encode(), b"M140 S1\n")
        self.assertEqual(p.set_sewing_motor(False).encode(), b"M140 S0\n")
        self.assertEqual(p.set_sewing_motor(50).encode(), b"M140 S50\n")
        self.assertEqual(p.set_sewing_motor(100).encode(), b"M140 S100\n")
        self.assertEqual(p.set_sewing_motor(0).encode(), b"M140 S0\n")
        self.assertEqual(p.read_sewing_status().encode(), b"M141\n")
        with self.assertRaises(ValueError):
            p.set_sewing_motor(101)
        with self.assertRaises(ValueError):
            p.set_sewing_motor(-1)

    def test_m141_parsing(self):
        rep = p.parse_reply("ok M141 sc=50 sv=40 sec=1 f10=500 dl=5800 w=0")
        st = p.SewingStatus.from_reply(rep)
        self.assertEqual(st.target_pct, 50)
        self.assertEqual(st.current_pct, 40)
        self.assertTrue(st.mains_ok)
        self.assertAlmostEqual(st.freq_hz, 50.0)
        self.assertEqual(st.delay_us, 5800)
        self.assertEqual(st.window_us, 0)

    def test_flags(self):
        on, off = p.set_sewing_motor(True), p.set_sewing_motor(False)
        self.assertTrue(on.is_motion)  # annulée en file par un ARRÊT
        self.assertFalse(off.is_motion)
        self.assertTrue(off.is_safety_stop)  # tentée même liaison perdue
        self.assertFalse(on.is_safety_stop)
        self.assertTrue(p.stop_all().is_safety_stop)
        self.assertFalse(p.read_status().is_safety_stop)

    def test_status_with_and_without_ac(self):
        base = "ok M111 t=5 x=0 y=0 vx=0 vy=0 es=0 win=0 mode=1 home=0 mv=0 al=0 va=0"
        old = p.MachineStatus.from_reply(p.parse_reply(base))
        self.assertIsNone(old.sewing_motor)
        self.assertFalse(old.sewing_relay_supported)
        new = p.MachineStatus.from_reply(p.parse_reply(base + " ac=1"))
        self.assertTrue(new.sewing_motor)
        self.assertEqual(p.format_status(new), base + " ac=1")
        self.assertEqual(p.format_status(old), base)


class SimulatorTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.sim = SimulatedMachine(clock=self.clock)
        self.sim.open()

    def test_boot_off_then_on_off(self):
        self.assertIs(status(self.sim).sewing_motor, False)
        self.assertEqual(send(self.sim, "M140 S1"), "ok M140 S1")
        self.assertIs(status(self.sim).sewing_motor, True)
        self.assertEqual(send(self.sim, "M140 S0"), "ok M140 S0")
        self.assertIs(status(self.sim).sewing_motor, False)

    def test_bad_parameters(self):
        for line in ("M140", "M140 S101", "M140 S-1", "M140 S1 X1"):
            self.assertEqual(send(self.sim, line), "err M140 2", line)

    def test_dimmer_speed_and_m141(self):
        self.assertEqual(send(self.sim, "M140 S50"), "ok M140 S50")
        self.assertIs(status(self.sim).sewing_motor, True)
        st = p.SewingStatus.from_reply(p.parse_reply(send(self.sim, "M141")))
        self.assertEqual(st.target_pct, 50)
        self.assertEqual(st.current_pct, 50)
        self.assertTrue(st.mains_ok)
        self.assertAlmostEqual(st.freq_hz, 50.0)
        self.assertEqual(st.delay_us, 4900)
        send(self.sim, "M140 S0")
        st0 = p.SewingStatus.from_reply(p.parse_reply(send(self.sim, "M141")))
        self.assertEqual(st0.target_pct, 0)
        self.assertEqual(st0.delay_us, 0)

    def test_no_mains_refuses_start_and_cuts_running_motor(self):
        self.sim.set_mains(False)
        self.assertEqual(send(self.sim, "M140 S50"), "err M140 8")
        self.sim.set_mains(True)
        self.assertEqual(send(self.sim, "M140 S50"), "ok M140 S50")
        self.sim.set_mains(False)
        st = status(self.sim)
        self.assertFalse(st.sewing_motor)
        self.assertTrue(st.alarms & p.Alarm.MOTOR_NO_MAINS)

    def test_m110_cuts_relay(self):
        send(self.sim, "M140 S1")
        self.assertEqual(send(self.sim, "M110"), "ok M110")
        self.assertFalse(self.sim.relay_on)

    def test_watchdog_cuts_relay_even_with_axes_idle(self):
        send(self.sim, "M113 T200")
        send(self.sim, "M140 S1")
        self.clock.run(self.sim, 0.5)  # le PC se tait
        st = status(self.sim)
        self.assertFalse(st.sewing_motor)
        self.assertTrue(st.alarms & p.Alarm.WATCHDOG)

    def test_no_watchdog_alarm_when_everything_is_off(self):
        send(self.sim, "M113 T200")
        self.clock.run(self.sim, 0.5)
        self.assertEqual(status(self.sim).alarms, p.Alarm.NONE)

    def test_start_refused_under_blocking_alarm_stop_accepted(self):
        send(self.sim, "M113 T200")
        send(self.sim, "M140 S1")
        self.clock.run(self.sim, 0.5)
        self.assertEqual(send(self.sim, "M140 S1"), "err M140 6")
        self.assertEqual(send(self.sim, "M140 S0"), "ok M140 S0")
        send(self.sim, "M114")
        self.assertEqual(send(self.sim, "M140 S1"), "ok M140 S1")

    def test_reboot_cuts_relay(self):
        send(self.sim, "M140 S1")
        self.sim.reboot()
        self.assertFalse(self.sim.relay_on)

    def test_needle_turns_only_with_relay(self):
        self.sim.set_sewing_rpm(600)
        self.clock.run(self.sim, 0.5, poll=0.01)
        self.assertEqual(status(self.sim).window_us, 0)  # relais au repos : aucune fenêtre
        send(self.sim, "M140 S1")
        self.clock.run(self.sim, 0.5, poll=0.01)
        self.assertAlmostEqual(status(self.sim).window_us, 33_333, delta=1500)
        send(self.sim, "M140 S0")
        self.assertFalse(self.sim.sewing_turning)
        self.assertFalse(status(self.sim).window_open)

    def test_firmware_without_relay(self):
        sim = SimulatedMachine(clock=self.clock, sewing_relay=False)
        sim.open()
        self.assertEqual(send(sim, "M140 S1"), "err M140 1")
        self.assertIsNone(status(sim).sewing_motor)

    def test_v1_ignores_m140(self):
        sim = SimulatedMachine(clock=self.clock, firmware_version=1)
        sim.open()
        sim.write(b"M140 S1\n")
        self.assertEqual(sim.read(0), b"")


class SafetyTest(unittest.TestCase):
    def test_can_start_sewing(self):
        self.assertTrue(can_start_sewing(MachineState.READY, make_status(ac=False)))
        self.assertTrue(can_start_sewing(MachineState.EMBROIDERY, make_status(ac=False)))  # pas de verrou de mode
        self.assertFalse(can_start_sewing(MachineState.READY, make_status(ac=None)))  # firmware sans relais
        self.assertFalse(can_start_sewing(MachineState.READY, None))
        for state in (MachineState.DISCONNECTED, MachineState.LOST, MachineState.STALE,
                      MachineState.ALARM, MachineState.V1_DIAGNOSTIC):
            self.assertFalse(can_start_sewing(state, make_status(ac=False)), state)


class FakeLink:
    protocol = 2

    def __init__(self):
        self.sent = []

    def submit(self, command, urgent=False):
        self.sent.append((str(command), urgent))
        return len(self.sent)


class ControllerTest(unittest.TestCase):
    def setUp(self):
        self.model = MachineModel()
        self.model.set_link_state(LinkState.CONNECTED, protocol=2)
        self.ctrl = MotionController(self.model, AppConfig())
        self.link = FakeLink()
        self.ctrl._link = self.link
        self.messages = []
        self.ctrl.message.connect(lambda level, text: self.messages.append((level, text)))

    def feed(self, st):
        self.model.update_status(st)
        self.ctrl.on_status(st)

    def test_start_needs_supporting_firmware(self):
        self.feed(make_status(ac=None))
        self.assertFalse(self.ctrl.set_sewing_motor(True))
        self.assertEqual(self.link.sent, [])
        self.assertFalse(self.ctrl.can_stop_sewing)  # rien à couper : la carte ne pilote pas le relais

    def test_start_then_confirmation(self):
        self.feed(make_status(ac=False))
        self.assertTrue(self.ctrl.set_sewing_motor(True))
        self.assertEqual(self.link.sent, [("M140 S1", False)])
        self.assertIs(self.ctrl.sewing_request, True)  # envoyée, pas encore confirmée
        self.feed(make_status(ac=True, t_ms=2))
        self.assertIsNone(self.ctrl.sewing_request)

    def test_stop_is_urgent_and_always_tried(self):
        self.feed(make_status(ac=True))
        self.assertTrue(self.ctrl.set_sewing_motor(False))
        self.assertEqual(self.link.sent, [("M140 S0", True)])

    def test_software_stop_sends_m110(self):
        self.feed(make_status(ac=True))
        self.ctrl.stop()
        self.assertEqual(self.link.sent[-1], ("M110", True))
        self.feed(make_status(ac=False, t_ms=2))
        self.assertEqual(self.messages[-1][0], "info")

    def test_cut_by_board_is_reported(self):
        self.feed(make_status(ac=True))
        self.feed(make_status(ac=False, alarms=p.Alarm.WATCHDOG, t_ms=2))
        self.assertEqual(self.messages[-1][0], "warning")
        self.assertIn("coupé par la carte", self.messages[-1][1])


if __name__ == "__main__":
    unittest.main()
