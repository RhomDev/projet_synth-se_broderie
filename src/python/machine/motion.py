"""Traduction des intentions de l'opérateur en commandes, après contrôle de sécurité.

Jog continu :
- avant l'origine : consigne de vitesse (M120), vitesse plafonnée, les fins de course
  protègent ;
- après l'origine (course connue) : déplacement absolu (M123) vers la limite logicielle
  dans le sens demandé. Même si le PC se fige, la carte s'arrête à la limite.
Le relâchement du bouton envoie M120 X0/Y0 : arrêt sur rampe, qui remplace le
mouvement en cours.

Moteur de couture : marche/arrêt par relais (M140), vitesse réglée à la main. L'ARRÊT
logiciel (M110) coupe aussi le relais côté firmware ; la déconnexion et la fermeture
de l'application passent par cet ARRÊT.
"""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import QObject, Signal

from communication import protocol as p
from communication.link import CommandResult, LinkState, MachineLink, Outcome
from communication.protocol import MachineStatus

from .config import AppConfig, save_config
from .safety import can_home, can_move, can_start_sewing, check_relative, check_target, soft_bounds, speed_cap
from .state import MachineModel

log = logging.getLogger("brodeuse.mouvement")

CALIBRATION_TIMEOUT_S = 300.0


class MotionController(QObject):
    message = Signal(str, str)  # niveau (info, warning, error), texte
    command_status = Signal(str, str)  # commande, statut (envoyée, confirmée, refusée…)
    command_result = Signal(object)  # CommandResult
    calibration_changed = Signal(str)  # avancement ; chaîne vide = terminé
    config_changed = Signal()
    sewing_changed = Signal()  # demande de marche/arrêt du moteur de couture envoyée ou close

    def __init__(self, model: MachineModel, config: AppConfig, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self.config = config
        self._link: MachineLink | None = None
        self._sent: dict[int, p.Command] = {}
        self._last_limits: tuple[int, int] | None = None
        self._jog = (0, 0)
        self._initialized = False
        self._homing = False
        self._calib: dict | None = None
        self.jog_speed_mm_s = config.manual.speed_mm_s
        self.jog_accel_mm_s2 = config.manual.accel_mm_s2
        # Moteur de couture : état demandé, en attente de confirmation par « ac » (M111).
        self.sewing_request: bool | None = None
        self.sewing_status: p.SewingStatus | None = None
        self.sewing_dimmer_supported: bool | None = None  # sondé par M141 à la connexion
        self._sewing_off_by_app = False  # dernier arrêt demandé par l'application
        self._sewing_was_on = False
        model.reboot_detected.connect(self._on_reboot)

    # ------------------------------------------------------------ liaison

    def attach(self, link: MachineLink) -> None:
        self._link = link
        self._initialized = False
        self._last_limits = None
        link.command_finished.connect(self._on_result)
        link.state_changed.connect(self._on_link_state)

    def detach(self) -> None:
        self._link = None
        self._sent.clear()
        self._jog = (0, 0)
        self.sewing_request = None
        self.sewing_status = None
        self.sewing_dimmer_supported = None
        self._sewing_was_on = False
        self.sewing_changed.emit()
        if self._calib:
            self._calib = None
            self.calibration_changed.emit("")

    def _on_link_state(self, state: LinkState) -> None:
        if state is LinkState.CONNECTED and not self._initialized:
            self._initialized = True
            if self._link is not None and self._link.protocol == 2:
                self._initialize()  # firmware v1 : aucune commande n'est envoyée
        elif state is LinkState.LOST:
            self._jog = (0, 0)
            if self._calib:
                self._abort_calibration("liaison perdue")

    def _on_reboot(self) -> None:
        self.message.emit("error", "La carte a redémarré : origine et réglages perdus. Réinitialisation.")
        self._jog = (0, 0)
        if self._calib:
            self._abort_calibration("redémarrage de la carte")
        self._initialize()

    def _initialize(self) -> None:
        """Réglages envoyés à chaque connexion (la carte redémarre à l'ouverture du port)."""
        self._last_limits = None
        self.sewing_status = None
        self.sewing_dimmer_supported = None
        self._send(p.set_mode(manual=True))
        self._send_watchdog()
        self._ensure_limits(self.effective_speed())
        self._send(p.read_sewing_status())  # sonde M141 (variateur AC)

    def apply_config(self, config: AppConfig) -> None:
        self.config = config
        self.jog_speed_mm_s = min(self.jog_speed_mm_s, config.limits.speed_max_mm_s)
        self.jog_accel_mm_s2 = min(self.jog_accel_mm_s2, config.limits.accel_max_mm_s2)
        self._last_limits = None
        if self.model.connected:
            self._send_watchdog()
        self.config_changed.emit()

    def _send_watchdog(self) -> None:
        s = self.config.safety
        self._send(p.set_watchdog(s.watchdog_ms if s.watchdog_enabled else 0))

    # ------------------------------------------------------------ envoi

    def _send(self, command: p.Command, urgent: bool = False) -> int | None:
        if self._link is None:
            self.message.emit("error", f"{command} non envoyée : aucune liaison")
            return None
        request_id = self._link.submit(command, urgent=urgent)
        self._sent[request_id] = command
        self.command_status.emit(str(command), "envoyée")
        return request_id

    def _on_result(self, result: CommandResult) -> None:
        self._sent.pop(result.request_id, None)
        text = str(result.command)
        status = result.outcome.value + (f" ({result.detail})" if result.detail else "")
        self.command_status.emit(text, status)
        if result.command.code == p.SEWING_MOTOR_CODE and result.outcome is not Outcome.CONFIRMED:
            self.sewing_request = None  # la carte n'a pas accepté : l'état affiché reste celui de « ac »
            self.sewing_changed.emit()
        if result.command.code == p.SEWING_STATUS_CODE:
            if result.outcome is Outcome.CONFIRMED and result.reply is not None:
                self.sewing_dimmer_supported = True
                self.sewing_status = p.SewingStatus.from_reply(result.reply)
                self.sewing_changed.emit()
            elif result.reply is not None and result.reply.error is p.ErrorCode.UNKNOWN_COMMAND:
                self.sewing_dimmer_supported = False
                self.sewing_status = None
                self.sewing_changed.emit()
        if result.outcome is Outcome.SENT:
            pass  # ligne v1 : envoyée, aucun accusé possible (affiché dans la barre d'état)
        elif result.outcome is Outcome.CONFIRMED:
            if result.command.code == p.SEWING_MOTOR_CODE and self.sewing_dimmer_supported:
                self.refresh_sewing_status()
            if result.command.code == 113 and result.reply:
                self.model.watchdog_ms = result.reply.values.get("T", 0)
                self.model.changed.emit()
            if result.command.code == 130:
                # posé à la confirmation : l'état reçu juste avant M130 ne montrait aucun mouvement
                self.model.homing_requested = True
                self._homing = True
        else:
            if result.command.code == 121:
                self._last_limits = None
            if result.command.code == 130:
                self.model.homing_requested = False
            level = "warning" if result.outcome in (Outcome.REJECTED, Outcome.CANCELLED) else "error"
            self.message.emit(level, f"{text} {status}")
        if self._calib and result.request_id == self._calib.get("wait_id"):
            if result.outcome is Outcome.CONFIRMED:
                self._calib["confirmed"] = True
            else:
                self._abort_calibration(f"{text} {status}")
        self.command_result.emit(result)

    def send(self, command, urgent: bool = False) -> int | None:
        """Envoi direct (ligne de test). Les vérifications sont à la charge de l'appelant."""
        return self._send(command, urgent)

    def _ensure_limits(self, speed_mm_s: float) -> None:
        u = self.config.common_units
        accel = min(self.jog_accel_mm_s2, self.config.limits.accel_max_mm_s2)
        limits = (u.accel_to_fw(accel), u.speed_magnitude_to_fw(speed_mm_s))
        if limits != self._last_limits:
            self._send(p.set_motion_limits(*limits))
            self._last_limits = limits

    # --------------------------------------------------------- intentions

    @property
    def homed(self) -> bool:
        st = self.model.status
        return bool(st and st.homed)

    def effective_speed(self) -> float:
        return min(self.jog_speed_mm_s, speed_cap(self.config, self.homed))

    def _refuse(self, reason: str) -> None:
        self.message.emit("warning", f"Mouvement refusé : {reason}")

    def _check(self, homing: bool = False) -> MachineStatus | None:
        decision = (can_home if homing else can_move)(self.model.state, self.model.status)
        if not decision:
            self._refuse(decision.reason)
            return None
        if self._calib:
            self._refuse("mesure des courses en cours")
            return None
        return self.model.status

    def jog_start(self, sx: int, sy: int) -> None:
        """Jog continu dans la direction (sx, sy) ∈ {-1, 0, 1}²."""
        st = self._check()
        if st is None:
            return
        speed = self.effective_speed()
        self._ensure_limits(speed)
        speeds: dict[str, int] = {}
        targets: dict[str, int] = {}
        for axis, sign, homed, pos in (("X", sx, st.homed_x, st.x), ("Y", sy, st.homed_y, st.y)):
            if sign == 0:
                continue
            units = self.config.axis(axis).units
            bounds = soft_bounds(self.config, axis)
            if homed and bounds:
                lo, hi = bounds
                current = units.steps_to_mm(pos)
                if (sign > 0 and current >= hi) or (sign < 0 and current <= lo):
                    self.message.emit("warning", f"{axis} : limite logicielle atteinte")
                    continue
                targets[axis] = units.mm_to_steps(hi if sign > 0 else lo)
            else:
                speeds[axis] = units.speed_to_fw(sign * speed)
        if targets:
            self._send(p.move_absolute(targets.get("X"), targets.get("Y")))
        if speeds:
            self._send(p.set_speeds(speeds.get("X"), speeds.get("Y")))
        self._jog = (sx if ("X" in targets or "X" in speeds) else 0, sy if ("Y" in targets or "Y" in speeds) else 0)

    def jog_stop(self) -> None:
        sx, sy = self._jog
        self._jog = (0, 0)
        if (sx or sy) and self._link is not None:
            self._send(p.set_speeds(0 if sx else None, 0 if sy else None))

    @property
    def jogging(self) -> bool:
        return self._jog != (0, 0)

    def step(self, dx_mm: float, dy_mm: float) -> None:
        st = self._check()
        if st is None:
            return
        for axis, delta in (("X", dx_mm), ("Y", dy_mm)):
            if delta:
                decision = check_relative(self.config, st, axis, delta)
                if not decision:
                    return self._refuse(decision.reason)
        dx = self.config.x.units.mm_to_steps(dx_mm) if dx_mm else None
        dy = self.config.y.units.mm_to_steps(dy_mm) if dy_mm else None
        if not dx and not dy:
            return self._refuse("incrément inférieur à un micropas")
        self._ensure_limits(self.effective_speed())
        self._send(p.move_relative(dx or None, dy or None))

    def go_to(self, x_mm: float, y_mm: float) -> bool:
        st = self._check()
        if st is None:
            return False
        decision = check_target(self.config, st, x_mm, y_mm)
        if not decision:
            self._refuse(decision.reason)
            return False
        self._ensure_limits(self.effective_speed())
        self._send(p.move_absolute(self.config.x.units.mm_to_steps(x_mm), self.config.y.units.mm_to_steps(y_mm)))
        return True

    def home(self) -> None:
        if self._check(homing=True) is None:
            return
        f = self.config.common_units.speed_magnitude_to_fw(self.config.manual.home_speed_mm_s)
        self._send(p.home(x=True, y=True, speed=f))

    def stop(self) -> None:
        """Arrêt logiciel : prioritaire, annule les mouvements en attente."""
        self._jog = (0, 0)
        if self._calib:
            self._calib = None
            self.calibration_changed.emit("")
            self.message.emit("warning", "Mesure des courses interrompue par l'arrêt")
        self.model.homing_requested = False
        self._homing = False
        if self._link is None or self._link.protocol == 1:
            return  # firmware v1 : l'application n'a lancé aucun mouvement
        self._sewing_off_by_app = True
        if self.sewing_request:
            self.sewing_request = None  # la marche en file est annulée par l'arrêt
            self.sewing_changed.emit()
        self._send(p.stop_all(), urgent=True)  # le firmware coupe aussi le relais

    def clear_alarms(self) -> None:
        self._send(p.clear_alarms())

    # ------------------------------------------------- moteur de couture

    def set_sewing_motor(self, speed: int | bool) -> bool:
        """Marche (0..100 % ou True, après contrôle) ou arrêt (0 ou False, toujours tenté, prioritaire)."""
        on = bool(speed) if isinstance(speed, bool) else int(speed) > 0
        if on:
            decision = can_start_sewing(self.model.state, self.model.status)
            if not decision:
                self.message.emit("warning", f"Moteur de couture : marche refusée ({decision.reason})")
                return False
            self._sewing_off_by_app = False
            self.sewing_request = True
            self._send(p.set_sewing_motor(speed))
        else:
            if not self._can_send_sewing_off():
                return False
            self._sewing_off_by_app = True
            self.sewing_request = False
            self._send(p.set_sewing_motor(0), urgent=True)
        self.sewing_changed.emit()
        return True

    def refresh_sewing_status(self) -> None:
        """Interroge M141 si le firmware gère le variateur AC."""
        if (
            self._link is not None
            and self._link.protocol == 2
            and self.sewing_dimmer_supported is not False
        ):
            self._send(p.read_sewing_status())

    @property
    def can_stop_sewing(self) -> bool:
        return self._can_send_sewing_off()

    def _can_send_sewing_off(self) -> bool:
        """Faux seulement si l'on sait que la carte ne pilote pas le relais (v1, ou v2 sans « ac »)."""
        if self._link is None or self._link.protocol != 2:
            return False
        st = self.model.status
        return not (st is not None and self.model.fresh and not st.sewing_relay_supported)

    def _track_sewing(self, st: MachineStatus) -> None:
        on = bool(st.sewing_motor)
        if self.sewing_request is not None and st.sewing_motor is self.sewing_request:
            self.sewing_request = None  # demande confirmée par la ligne d'état
            self.sewing_changed.emit()
        if self._sewing_was_on and not on:
            if self._sewing_off_by_app:
                self.message.emit("info", "Moteur de couture arrêté (relais coupé, confirmé par la carte)")
            else:
                self.message.emit("warning", "Moteur de couture coupé par la carte "
                                             "(chien de garde, alarme bloquante ou redémarrage)")
            self.sewing_request = None
            self.sewing_changed.emit()
        elif not self._sewing_was_on and on:
            self.message.emit("info", "Moteur de couture en marche (relais collé, confirmé par la carte)")
        self._sewing_was_on = on
        if on:
            self._sewing_off_by_app = False

    # ------------------------------------------------- mesure des courses

    def start_calibration(self) -> None:
        st = self._check(homing=True)
        if st is None:
            return
        if not st.homed:
            return self._refuse("faites d'abord la prise d'origine")
        self._calib = {"axes": ["X", "Y"], "index": 0, "results": {}}
        self._calibration_approach()

    def _calibration_approach(self) -> None:
        axis = self._calib["axes"][self._calib["index"]]
        speed = self.config.manual.calibration_speed_mm_s
        units = self.config.axis(axis).units
        self._ensure_limits(speed)
        cmd = p.set_speeds(**{"vx" if axis == "X" else "vy": units.speed_to_fw(speed)})
        self._calib.update(phase="approach", t0=time.monotonic(), confirmed=False, wait_id=self._send(cmd))
        self.calibration_changed.emit(f"Mesure de la course {axis} : avance lente vers {axis}max…")

    def on_status(self, st: MachineStatus) -> None:
        self._track_sewing(st)
        if self._homing and not st.moving:
            self._homing = False
            if st.homed:
                self.message.emit("info", "Prise d'origine terminée : position référencée sur Xmin, Ymin")
            else:
                self.message.emit("error", "Prise d'origine interrompue : position non référencée")
        c = self._calib
        if not c:
            return
        if st.blocking_alarm:
            return self._abort_calibration("alarme bloquante")
        if time.monotonic() - c["t0"] > CALIBRATION_TIMEOUT_S:
            return self._abort_calibration("délai dépassé")
        if not c["confirmed"]:
            return
        axis = c["axes"][c["index"]]
        moving = st.moving_x if axis == "X" else st.moving_y
        at_max = st.endstops.x_max if axis == "X" else st.endstops.y_max
        units = self.config.axis(axis).units
        if c["phase"] == "approach" and at_max and not moving:
            travel = units.steps_to_mm(st.x if axis == "X" else st.y)
            c["results"][axis] = travel
            self.message.emit("info", f"Course {axis} mesurée : {travel:.2f} mm")
            self._send(p.clear_alarms())  # bit « fin de course touchée » attendu ici
            self._ensure_limits(self.effective_speed())
            back = units.mm_to_steps(self.config.limits.soft_margin_mm)
            cmd = p.move_absolute(**{"x" if axis == "X" else "y": back})
            c.update(phase="return", confirmed=False, wait_id=self._send(cmd))
            self.calibration_changed.emit(f"Course {axis} : {travel:.2f} mm. Retour vers l'origine…")
        elif c["phase"] == "return" and not moving:
            c["index"] += 1
            if c["index"] < len(c["axes"]):
                self._calibration_approach()
            else:
                self._finish_calibration()

    def _finish_calibration(self) -> None:
        results = self._calib["results"]
        self._calib = None
        for axis, travel in results.items():
            self.config.axis(axis).travel_mm = round(travel, 3)
        try:
            path = save_config(self.config)
            self.message.emit("info", f"Courses enregistrées dans {path}")
        except (OSError, ValueError) as exc:
            self.message.emit("error", f"Courses mesurées mais non enregistrées : {exc}")
        self.calibration_changed.emit("")
        self.config_changed.emit()

    def _abort_calibration(self, reason: str) -> None:
        self._calib = None
        if self._link is not None:
            self._send(p.stop_all(), urgent=True)
        self.calibration_changed.emit("")
        self.message.emit("error", f"Mesure des courses interrompue : {reason}")

    @property
    def calibrating(self) -> bool:
        return self._calib is not None
