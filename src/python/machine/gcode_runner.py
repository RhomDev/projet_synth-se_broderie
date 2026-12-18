"""Exécution ligne par ligne d'un ``GcodeProgram`` via ``MotionController`` / ``MachineLink``.

Chaque instruction est traduite en commandes du protocole v2 (``M121``, ``M123``,
``M130``, ``M140``), envoyée séquentiellement avec attente de l'acquittement ``ok``
(``Outcome.CONFIRMED``), puis — pour les mouvements — attente de la fin physique
du déplacement via ``M111`` (``not status.moving``) avant de passer à la ligne
suivante.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from communication import protocol as p
from communication.link import CommandResult, Outcome
from communication.protocol import Alarm, MachineStatus

from .gcode import (
    DwellCommand,
    GcodeProgram,
    GcodeStep,
    HomeCommand,
    MoveCommand,
    PauseCommand,
    ProgramEndCommand,
    SpindleCommand,
    validate_program_bounds,
)
from .safety import can_move, speed_cap
from .state import MachineModel


class GcodeRunner(QObject):
    progress = Signal(int, int, str)  # index courant, total, texte d'état
    state_changed = Signal(str)  # idle | running | paused
    pause_requested = Signal(str)  # message de pause opérateur (M0/M1/M6/M600)
    finished = Signal(str, str)  # niveau (info, warning, error), message
    trace_point = Signal(float, float)  # position courante en mm

    def __init__(self, motion, model: MachineModel, parent=None) -> None:
        super().__init__(parent)
        self.motion = motion
        self.model = model
        self._program: GcodeProgram | None = None
        self._state = "idle"  # idle | running | paused
        self._phase = ""  # "" | wait_limits | wait_ack | wait_motion | wait_dwell | wait_pause_spindle
        self._index = 0
        self._wait_id: int | None = None
        self._last_limits: tuple[int, int] | None = None
        self._pause_after_step = False
        self._pending_pause_msg = ""
        self._dwell_timer = QTimer(self)
        self._dwell_timer.setSingleShot(True)
        self._dwell_timer.timeout.connect(self._on_dwell_done)
        if hasattr(motion, "command_result"):
            motion.command_result.connect(self._on_command_result)

    @property
    def state(self) -> str:
        return self._state

    @property
    def running(self) -> bool:
        return self._state in ("running", "paused")

    def can_start(self, program: GcodeProgram | None) -> tuple[bool, str]:
        if self.running:
            return False, "une exécution G-code est déjà en cours"
        if program is None or not program.valid:
            return False, "aucun fichier G-code valide chargé"
        if self.model.protocol != 2:
            return False, "firmware v2 requis pour exécuter un G-code"
        decision = can_move(self.model.state, self.model.status)
        if not decision:
            return False, decision.reason
        if self.motion.calibrating or self.motion.jogging:
            return False, "un autre mouvement est en cours"
        st = self.model.status
        assert st is not None
        if not st.homed and not program.starts_with_homing:
            return False, "faites la prise d'origine (ou commencez le programme par G28)"
        bound_errors = validate_program_bounds(program, self.motion.config)
        if bound_errors:
            return False, bound_errors[0]
        return True, ""

    def start(self, program: GcodeProgram) -> bool:
        ok, reason = self.can_start(program)
        if not ok:
            self.finished.emit("warning", f"Exécution G-code refusée : {reason}")
            return False
        self._program = program
        self._index = 0
        self._wait_id = None
        self._last_limits = None
        self._pause_after_step = False
        self._pending_pause_msg = ""
        self._set_state("running")
        self._dispatch_current()
        return True

    def request_pause(self) -> None:
        if self._state != "running":
            return
        if self._phase == "wait_dwell":
            self._dwell_timer.stop()
            self._index += 1
            self._enter_pause("Pause demandée par l'opérateur")
            return
        self._pause_after_step = True
        self._pending_pause_msg = "Pause demandée par l'opérateur"
        self._emit_progress("Mise en pause après l'instruction en cours…")

    def resume(self) -> None:
        if self._state != "paused" or self._program is None:
            return
        decision = can_move(self.model.state, self.model.status)
        if not decision:
            self.finished.emit("warning", f"Reprise impossible : {decision.reason}")
            return
        self._set_state("running")
        self._dispatch_current()

    def abort(self, reason: str) -> None:
        if not self.running:
            return
        self._dwell_timer.stop()
        self.motion.send(p.stop_all(), urgent=True)
        self._cleanup("error", f"G-code interrompu (ligne {self._current_line_no()}) : {reason}")

    def notify_stopped(self) -> None:
        """Appelé par l'ARRÊT logiciel (Échap) : M110 déjà envoyé par MotionController."""
        if not self.running:
            return
        self._dwell_timer.stop()
        self._cleanup("warning", f"G-code arrêté par l'opérateur à la ligne {self._current_line_no()}")

    # -------------------------------------------------------------- interne

    def _current_line_no(self) -> int:
        if self._program and 0 <= self._index < len(self._program.steps):
            return self._program.steps[self._index].line_no
        return 0

    def _set_state(self, new_state: str) -> None:
        if new_state != self._state:
            self._state = new_state
            self.state_changed.emit(new_state)

    def _emit_progress(self, text: str) -> None:
        total = len(self._program.steps) if self._program else 0
        self.progress.emit(min(self._index, total), total, text)

    def _cleanup(self, level: str, message: str) -> None:
        self._phase = ""
        self._wait_id = None
        self._pause_after_step = False
        self._last_limits = None
        if hasattr(self.motion, "_last_limits"):
            self.motion._last_limits = None
        self._set_state("idle")
        self._emit_progress(message)
        self.finished.emit(level, message)

    def _dispatch_current(self) -> None:
        if self._program is None or self._state != "running":
            return
        if self._pause_after_step:
            self._pause_after_step = False
            self._enter_pause(self._pending_pause_msg or "Pause opérateur")
            return
        if self._index >= len(self._program.steps):
            self._finish_program()
            return

        step: GcodeStep = self._program.steps[self._index]
        st = self.model.status
        if st is None:
            return self.abort("état de la machine inconnu")
        if st.blocking_alarm:
            return self.abort("alarme bloquante active")

        self._emit_progress(f"Ligne {step.line_no} : {step.raw}")

        if isinstance(step, ProgramEndCommand):
            if st.sewing_relay_supported and st.sewing_motor:
                self._send_and_wait_ack(p.set_sewing_motor(False))
            else:
                self._finish_program()
            return

        if isinstance(step, PauseCommand):
            self._index += 1
            self._enter_pause(step.message)
            return

        if isinstance(step, SpindleCommand):
            if not st.sewing_relay_supported:
                self.motion.message.emit("warning", f"Ligne {step.line_no} : relais couture non géré par ce firmware")
                self._index += 1
                self._dispatch_current()
                return
            self._send_and_wait_ack(p.set_sewing_motor(step.on))
            return

        if isinstance(step, DwellCommand):
            ms = max(0, int(round(step.duration_s * 1000)))
            self._phase = "wait_dwell"
            self._dwell_timer.start(ms)
            return

        if isinstance(step, HomeCommand):
            f = self.motion.config.common_units.speed_magnitude_to_fw(self.motion.config.manual.home_speed_mm_s)
            self._send_and_wait_ack(p.home(x=step.x, y=step.y, speed=f))
            return

        if isinstance(step, MoveCommand):
            cfg = self.motion.config
            accel_fw = cfg.common_units.accel_to_fw(
                min(self.motion.jog_accel_mm_s2, cfg.limits.accel_max_mm_s2)
            )
            if step.feed_mm_min is not None:
                speed_mm_s = min(step.feed_mm_min / 60.0, speed_cap(cfg, homed=True))
            else:
                speed_mm_s = self.motion.effective_speed()
            speed_fw = cfg.common_units.speed_magnitude_to_fw(max(0.1, speed_mm_s))
            limits = (accel_fw, speed_fw)
            if limits != self._last_limits:
                req_id = self.motion.send(p.set_motion_limits(*limits))
                if req_id is None:
                    return self.abort("liaison indisponible")
                self._wait_id = req_id
                self._phase = "wait_limits"
                self._last_limits = limits
                return
            self._send_move(step)

    def _send_move(self, step: MoveCommand) -> None:
        cfg = self.motion.config
        sx = cfg.x.units.mm_to_steps(step.x_mm)
        sy = cfg.y.units.mm_to_steps(step.y_mm)
        self._send_and_wait_ack(p.move_absolute(sx, sy))

    def _send_and_wait_ack(self, command: p.Command) -> None:
        req_id = self.motion.send(command)
        if req_id is None:
            return self.abort("liaison indisponible")
        self._wait_id = req_id
        self._phase = "wait_ack"

    def _enter_pause(self, message: str) -> None:
        st = self.model.status
        if st is not None and st.sewing_relay_supported and st.sewing_motor:
            req_id = self.motion.send(p.set_sewing_motor(False), urgent=True)
            if req_id is None:
                return self.abort("liaison indisponible")
            self._pending_pause_msg = message
            self._wait_id = req_id
            self._phase = "wait_pause_spindle"
            return
        self._phase = ""
        self._set_state("paused")
        self._emit_progress(f"En pause — {message}")
        self.pause_requested.emit(message)

    def _finish_program(self) -> None:
        assert self._program is not None
        total = len(self._program.steps)
        self._index = total
        self._cleanup("info", f"Programme G-code terminé ({total} instructions exécutées).")

    # ------------------------------------------------------------ événements

    def _on_dwell_done(self) -> None:
        if self._state != "running" or self._phase != "wait_dwell":
            return
        self._phase = ""
        self._index += 1
        self._dispatch_current()

    def _on_command_result(self, result: CommandResult) -> None:
        if self._state != "running" or result.request_id != self._wait_id:
            return
        self._wait_id = None
        if result.outcome is not Outcome.CONFIRMED:
            if self._phase == "wait_limits":
                self._last_limits = None
            detail = f" ({result.detail})" if result.detail else ""
            return self.abort(f"{result.command} {result.outcome.value}{detail}")

        step = self._program.steps[self._index] if self._program and self._index < len(self._program.steps) else None

        if self._phase == "wait_limits":
            assert isinstance(step, MoveCommand)
            self._send_move(step)
            return

        if self._phase == "wait_pause_spindle":
            self._phase = ""
            self._set_state("paused")
            msg = self._pending_pause_msg or "Pause opérateur"
            self._emit_progress(f"En pause — {msg}")
            self.pause_requested.emit(msg)
            return

        if self._phase == "wait_ack":
            if isinstance(step, (MoveCommand, HomeCommand)):
                self._phase = "wait_motion"
                return
            if isinstance(step, ProgramEndCommand):
                self._finish_program()
                return
            # SpindleCommand confirmé
            self._phase = ""
            self._index += 1
            self._dispatch_current()

    def on_status(self, st: MachineStatus) -> None:
        if self._state != "running":
            return
        cfg = self.motion.config
        self.trace_point.emit(cfg.x.units.steps_to_mm(st.x), cfg.y.units.steps_to_mm(st.y))

        if st.blocking_alarm:
            return self.abort("alarme bloquante déclenchée")

        if self._phase != "wait_motion":
            return
        if st.moving:
            return

        step = self._program.steps[self._index] if self._program and self._index < len(self._program.steps) else None
        if isinstance(step, MoveCommand):
            if st.alarms & (Alarm.LIMIT_X | Alarm.LIMIT_Y):
                return self.abort("fin de course touchée pendant le déplacement")
        elif isinstance(step, HomeCommand):
            if (step.x and not st.homed_x) or (step.y and not st.homed_y):
                return self.abort("prise d'origine interrompue")

        self._phase = ""
        self._index += 1
        self._dispatch_current()
