"""Moteur de couture : marche/arrêt par le relais de PD2 (D19), vitesse réglée à la main.

L'état affiché vient du champ « ac » de la ligne d'état M111 : c'est l'état commandé
de la sortie du relais, pas une mesure de rotation du moteur. Une demande envoyée
reste affichée « demandée » tant que la carte ne l'a pas confirmée.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from communication.link import LinkState
from machine.safety import Decision
from machine.state import MachineModel

from .widgets import IndicatorTile, panel, section_title


class SewingPanel(QFrame):
    start_requested = Signal()
    stop_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        panel(self)
        self.tile = IndicatorTile(
            "Relais du moteur (PD2 / D19, contact NO)",
            "Champ « ac » de M111 : état commandé du relais, pas une mesure de rotation")
        note = QLabel("Vitesse réglée à la main sur la machine. ARRÊT (Échap), le chien de garde, "
                      "une alarme bloquante et la déconnexion coupent le relais.")
        note.setWordWrap(True)
        note.setProperty("role", "dim")

        self.start_button = QPushButton("Marche")
        self.start_button.setProperty("role", "primary")
        self.start_button.setMinimumHeight(40)
        self.start_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.start_button.clicked.connect(self.start_requested)
        self.stop_button = QPushButton("Arrêt moteur")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.setMinimumHeight(40)
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.stop_button.setToolTip("Coupe le relais (M140 S0), sans confirmation. N'arrête pas les axes.")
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
        lay.addLayout(buttons)
        lay.addWidget(note)

    def refresh(self, model: MachineModel, request: bool | None, can_start: Decision, can_stop: bool) -> None:
        self._refresh_tile(model, request)
        on = bool(model.status and model.fresh and model.status.sewing_motor)
        start_ok = bool(can_start) and not on and request is None
        self.start_button.setEnabled(start_ok)
        if start_ok:
            self.start_button.setToolTip("Met le moteur en marche (M140 S1), après confirmation")
        elif not can_start:
            self.start_button.setToolTip(f"Indisponible : {can_start.reason}")
        else:
            self.start_button.setToolTip("Moteur déjà en marche ou demande en cours")
        self.stop_button.setEnabled(can_stop)

    def _refresh_tile(self, model: MachineModel, request: bool | None) -> None:
        tile = self.tile
        if model.link_state is LinkState.DISCONNECTED:
            tile.set_state("inactive", "—", unknown=True)
            return
        if model.protocol == 1:
            tile.set_state("warning", "non piloté (firmware v1)",
                           "PD2 n'est pas commandé : l'état du relais dépend du câblage", unknown=True)
            return
        st = model.status
        if st is None or not model.fresh or model.link_state is not LinkState.CONNECTED:
            tile.set_state("warning", "inconnu", "aucune donnée récente de la carte", unknown=True)
            return
        if not st.sewing_relay_supported:
            tile.set_state("inactive", "non géré par ce firmware",
                           "champ « ac » absent : flashez la v2 à jour (M140)", unknown=True)
            return
        if request is True and not st.sewing_motor:
            tile.set_state("warning", "marche demandée…", "en attente de confirmation de la carte")
        elif request is False and st.sewing_motor:
            tile.set_state("warning", "arrêt demandé…", "en attente de confirmation de la carte")
        elif st.sewing_motor:
            tile.set_state("active", "en marche", "relais collé (état commandé, confirmé par M111)")
        else:
            tile.set_state("inactive", "arrêté", "relais au repos")
