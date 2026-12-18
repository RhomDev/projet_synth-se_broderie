"""Moteur de couture : variateur AC (PC6 / D31, ZC PD3 / D18, M140 S0..100 et M141)
ou relais simple (M140 S0/S1) selon le firmware détecté.

L'état marche/arrêt vient du champ « ac » de la ligne d'état M111 ; la consigne,
la rampe et la présence secteur viennent de M141 lorsque le variateur est actif.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from communication.link import LinkState
from communication.protocol import SewingStatus
from machine.safety import Decision
from machine.state import MachineModel

from .widgets import IndicatorTile, panel, section_title


class SewingPanel(QFrame):
    start_requested = Signal(int)
    speed_requested = Signal(int)
    stop_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        panel(self)
        self.tile = IndicatorTile(
            "Variateur AC du moteur (PC6 / D31, ZC PD3 / D18)",
            "Champ « ac » de M111 et télémétrie M141 (secteur, rampe, délai)")

        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 100)
        self.speed_slider.setValue(30)
        self.speed_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.speed_spin = QSpinBox()
        self.speed_spin.setRange(1, 100)
        self.speed_spin.setValue(30)
        self.speed_spin.setSuffix(" %")
        self.speed_spin.setFixedWidth(72)

        self.speed_slider.valueChanged.connect(self.speed_spin.setValue)
        self.speed_spin.valueChanged.connect(self.speed_slider.setValue)

        self.speed_row = QFrame()
        speed_lay = QHBoxLayout(self.speed_row)
        speed_lay.setContentsMargins(0, 0, 0, 0)
        speed_lay.setSpacing(8)
        speed_lay.addWidget(QLabel("Puissance :"))
        speed_lay.addWidget(self.speed_slider, 1)
        speed_lay.addWidget(self.speed_spin)

        self.telemetry_label = QLabel("Variateur : en attente de M141…")
        self.telemetry_label.setWordWrap(True)
        self.telemetry_label.setProperty("role", "dim")

        note = QLabel("ARRÊT (Échap), le chien de garde, une alarme bloquante, la perte du secteur "
                      "et la déconnexion coupent le moteur.")
        note.setWordWrap(True)
        note.setProperty("role", "dim")

        self.start_button = QPushButton("Marche")
        self.start_button.setProperty("role", "primary")
        self.start_button.setMinimumHeight(40)
        self.start_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.start_button.clicked.connect(self._on_start_or_apply)
        self.stop_button = QPushButton("Arrêt moteur")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.setMinimumHeight(40)
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_button.setToolTip("Coupe le moteur (M140 S0), sans confirmation. N'arrête pas les axes.")
        self.stop_button.clicked.connect(self.stop_requested)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.start_button, 1)
        buttons.addWidget(self.stop_button, 1)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(8)
        lay.addWidget(section_title("Moteur de couture"))
        lay.addWidget(self.tile)
        lay.addWidget(self.speed_row)
        lay.addWidget(self.telemetry_label)
        lay.addLayout(buttons)
        lay.addWidget(note)

        self._motor_on = False

    def _on_start_or_apply(self) -> None:
        pct = self.speed_spin.value()
        if self._motor_on:
            self.speed_requested.emit(pct)
        else:
            self.start_requested.emit(pct)

    def refresh(
        self,
        model: MachineModel,
        request: bool | None,
        can_start: Decision,
        can_stop: bool,
        dimmer_supported: bool | None = None,
        sewing_status: SewingStatus | None = None,
    ) -> None:
        self._refresh_tile(model, request, dimmer_supported, sewing_status)
        on = bool(model.status and model.fresh and model.status.sewing_motor)
        self._motor_on = on
        is_dimmer = dimmer_supported is not False
        self.speed_row.setVisible(is_dimmer)
        self.telemetry_label.setVisible(is_dimmer)

        if is_dimmer:
            if on:
                self.start_button.setText("Appliquer")
                start_ok = bool(can_start) and request is None
                self.start_button.setToolTip(
                    f"Appliquer la puissance {self.speed_spin.value()} % (M140 S{self.speed_spin.value()})"
                )
            else:
                self.start_button.setText("Marche")
                start_ok = bool(can_start) and request is None
                if start_ok:
                    self.start_button.setToolTip(
                        f"Met le moteur en marche à {self.speed_spin.value()} % (M140 S{self.speed_spin.value()})"
                    )
                elif not can_start:
                    self.start_button.setToolTip(f"Indisponible : {can_start.reason}")
                else:
                    self.start_button.setToolTip("Demande en cours")
        else:
            self.start_button.setText("Marche")
            start_ok = bool(can_start) and not on and request is None
            if start_ok:
                self.start_button.setToolTip("Met le moteur en marche (M140 S1), après confirmation")
            elif not can_start:
                self.start_button.setToolTip(f"Indisponible : {can_start.reason}")
            else:
                self.start_button.setToolTip("Moteur déjà en marche ou demande en cours")

        self.start_button.setEnabled(start_ok)
        self.stop_button.setEnabled(can_stop)

    def _refresh_tile(
        self,
        model: MachineModel,
        request: bool | None,
        dimmer_supported: bool | None,
        sewing_status: SewingStatus | None,
    ) -> None:
        tile = self.tile
        if model.link_state is LinkState.DISCONNECTED:
            tile.set_state("inactive", "—", unknown=True)
            self.telemetry_label.setText("Variateur : déconnecté")
            return
        if model.protocol == 1:
            tile.set_state("warning", "non piloté (firmware v1)",
                           "PC6/PD2 non commandés en v1", unknown=True)
            self.telemetry_label.setText("Variateur : indisponible en firmware v1")
            return
        st = model.status
        if st is None or not model.fresh or model.link_state is not LinkState.CONNECTED:
            tile.set_state("warning", "inconnu", "aucune donnée récente de la carte", unknown=True)
            return
        if not st.sewing_relay_supported:
            tile.set_state("inactive", "non géré par ce firmware",
                           "champ « ac » absent : flashez la v2 à jour (M140)", unknown=True)
            return

        if sewing_status is not None:
            mains = (f"Secteur OK ({sewing_status.freq_hz:.1f} Hz)"
                     if sewing_status.mains_ok else "Secteur ABSENT (pas de ZC sur PD3)")
            self.telemetry_label.setText(
                f"{mains} · Consigne {sewing_status.target_pct} % · "
                f"Rampe {sewing_status.current_pct} % · Délai {sewing_status.delay_us} µs"
            )
        elif dimmer_supported is None:
            self.telemetry_label.setText("Variateur : interrogation M141…")

        if request is True and not st.sewing_motor:
            tile.set_state("warning", "marche demandée…", "en attente de confirmation de la carte")
        elif request is False and st.sewing_motor:
            tile.set_state("warning", "arrêt demandé…", "en attente de confirmation de la carte")
        elif st.sewing_motor:
            pct = f" ({sewing_status.target_pct} %)" if sewing_status is not None else ""
            tile.set_state("active", f"en marche{pct}", "triac/relais actif (confirmé par M111)")
        elif sewing_status is not None and not sewing_status.mains_ok:
            tile.set_state("warning", "arrêté (secteur absent)", "aucun passage à zéro détecté sur PD3")
        else:
            tile.set_state("inactive", "arrêté", "sortie coupée")
