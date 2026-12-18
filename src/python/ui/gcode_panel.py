"""Panneau « Fichier G-code » : import, validation, aperçu et exécution ligne par ligne."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from machine.config import AppConfig
from machine.gcode import GcodeProgram, load_gcode_file, validate_program_bounds
from machine.safety import can_move
from machine.state import MachineModel

from . import theme
from .widgets import panel, section_title


class GcodePanel(QFrame):
    program_changed = Signal(object)  # GcodeProgram | None
    start_requested = Signal(object)  # GcodeProgram
    pause_requested = Signal()
    resume_requested = Signal()
    stop_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        panel(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)
        lay.addWidget(section_title("Fichier G-code externe"))

        intro = QLabel(
            "Importez un fichier .gcode, .nc ou .txt pour le prévisualiser sur le plateau "
            "et l'exécuter ligne par ligne avec attente d'acquittement (ok) du firmware."
        )
        intro.setWordWrap(True)
        intro.setProperty("role", "dim")
        lay.addWidget(intro)

        file_row = QHBoxLayout()
        file_row.setSpacing(6)
        self.import_button = QPushButton("Importer un G-code…")
        self.import_button.setProperty("role", "primary")
        self.import_button.clicked.connect(self.choose_file)
        self.clear_button = QPushButton("Effacer")
        self.clear_button.clicked.connect(self.clear_program)
        self.clear_button.setEnabled(False)
        file_row.addWidget(self.import_button, 1)
        file_row.addWidget(self.clear_button)
        lay.addLayout(file_row)

        self.file_label = QLabel("Aucun fichier chargé")
        self.file_label.setFont(theme.mono_font(9, bold=True))
        self.file_label.setWordWrap(True)
        lay.addWidget(self.file_label)

        self.summary_label = QLabel("")
        self.summary_label.setFont(theme.mono_font(8.8))
        self.summary_label.setWordWrap(True)
        self.summary_label.hide()
        lay.addWidget(self.summary_label)

        self.issues_label = QLabel("")
        self.issues_label.setWordWrap(True)
        self.issues_label.setProperty("role", "note")
        self.issues_label.hide()
        lay.addWidget(self.issues_label)

        self.reason_label = QLabel("")
        self.reason_label.setWordWrap(True)
        self.reason_label.setProperty("role", "note")
        self.reason_label.hide()
        lay.addWidget(self.reason_label)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.start_button = QPushButton("Démarrer…")
        self.start_button.setProperty("role", "primary")
        self.start_button.clicked.connect(self._on_start)
        self.pause_button = QPushButton("Pause")
        self.pause_button.clicked.connect(self._on_pause_resume)
        self.stop_button = QPushButton("Arrêter")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.clicked.connect(self.stop_requested)
        controls.addWidget(self.start_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        lay.addLayout(controls)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER}; "
            f"border-radius: 5px; text-align: center; min-height: 18px; }}"
            f"QProgressBar::chunk {{ background: {theme.ACCENT}; border-radius: 4px; }}"
        )
        lay.addWidget(self.progress_bar)

        self.progress_label = QLabel("")
        self.progress_label.setFont(theme.mono_font(8.5))
        self.progress_label.setWordWrap(True)
        self.progress_label.setStyleSheet(f"color: {theme.ACCENT};")
        lay.addWidget(self.progress_label)

        note = QLabel(
            "Note firmware v2 : M123 s'exécute actuellement en mode manuel (sans synchronisation "
            "sur la fenêtre optique TCST2300). Utiliser à sec / en simulation tant que M124 n'est pas flashé."
        )
        note.setWordWrap(True)
        note.setProperty("role", "dim")
        lay.addWidget(note)
        lay.addStretch(1)

        self._program: GcodeProgram | None = None
        self._runner_state = "idle"
        self._last_dir = ""
        self._update_buttons(can_run=False)

    @property
    def program(self) -> GcodeProgram | None:
        return self._program

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Importer un fichier G-code",
            self._last_dir,
            "Fichiers G-code (*.gcode *.nc *.txt);;Tous les fichiers (*)",
        )
        if not path:
            return
        self._last_dir = str(Path(path).parent)
        self.load_path(path)

    def load_path(self, path: str | Path) -> None:
        try:
            program = load_gcode_file(path)
        except OSError as exc:
            self.issues_label.setText(f"Lecture impossible : {exc}")
            self.issues_label.setStyleSheet(f"color: {theme.ERROR}; font-size: 9pt;")
            self.issues_label.show()
            return
        self.set_program(program)

    def set_program(self, program: GcodeProgram | None) -> None:
        self._program = program
        self.progress_bar.setRange(0, max(1, len(program.steps)) if program else 1)
        self.progress_bar.setValue(0)
        self.progress_label.setText("")
        self.clear_button.setEnabled(program is not None and self._runner_state == "idle")
        if program is None:
            self.file_label.setText("Aucun fichier chargé")
            self.summary_label.hide()
            self.issues_label.hide()
        else:
            name = program.path.name if program.path else "G-code"
            self.file_label.setText(name)
            lines = [
                f"Instructions : {len(program.steps)}  (G1 : {program.stitch_count}, G0 : {program.rapid_count})",
                f"Longueur G1  : {program.total_length_mm:.1f} mm · Pauses : {program.pause_count}",
            ]
            if program.bounds_mm is not None:
                x0, y0, x1, y1 = program.bounds_mm
                lines.append(f"Emprise X    : {x0:.2f} .. {x1:.2f} mm")
                lines.append(f"Emprise Y    : {y0:.2f} .. {y1:.2f} mm")
            if program.has_homing:
                lines.append("Prise d'origine G28 incluse")
            self.summary_label.setText("\n".join(lines))
            self.summary_label.show()
        self.program_changed.emit(program)

    def clear_program(self) -> None:
        if self._runner_state == "idle":
            self.set_program(None)

    def set_runner_state(self, state: str) -> None:
        self._runner_state = state
        running = state in ("running", "paused")
        self.import_button.setEnabled(not running)
        self.clear_button.setEnabled(not running and self._program is not None)
        self.pause_button.setText("Reprendre" if state == "paused" else "Pause")

    def set_progress(self, current: int, total: int, text: str) -> None:
        self.progress_bar.setRange(0, max(1, total))
        self.progress_bar.setValue(min(current, max(1, total)))
        self.progress_label.setText(text)

    def refresh(self, model: MachineModel, config: AppConfig, runner_can_start: tuple[bool, str],
                other_busy: bool) -> None:
        prog = self._program
        issues: list[str] = []
        is_error = False
        if prog is not None:
            if prog.errors:
                is_error = True
                shown = [str(e) for e in prog.errors[:5]]
                if len(prog.errors) > 5:
                    shown.append(f"… +{len(prog.errors) - 5} autre(s) erreur(s)")
                issues.extend(shown)
            else:
                bound_errors = validate_program_bounds(prog, config)
                if bound_errors:
                    is_error = True
                    issues.extend(bound_errors[:4])
            if prog.warnings:
                issues.extend(f"Avert. : {w}" for w in prog.warnings[:3])

        if issues:
            self.issues_label.setText("\n".join(issues))
            col = theme.ERROR if is_error else theme.WARNING
            self.issues_label.setStyleSheet(f"color: {col}; font-size: 9pt;")
            self.issues_label.show()
        else:
            self.issues_label.hide()

        ok, reason = runner_can_start
        if other_busy:
            ok, reason = False, "un autre mouvement ou test est en cours"
        elif model.protocol == 1:
            ok, reason = False, "firmware v1 : flashez le firmware v2"
        elif prog is not None and not ok and not reason:
            d = can_move(model.state, model.status)
            if not d:
                reason = d.reason

        if self._runner_state == "idle" and prog is not None and not is_error and not ok and reason:
            self.reason_label.setText(reason)
            self.reason_label.show()
        else:
            self.reason_label.hide()

        self._update_buttons(can_run=bool(ok and not is_error and prog is not None))

    def _update_buttons(self, can_run: bool) -> None:
        running = self._runner_state in ("running", "paused")
        self.start_button.setEnabled(not running and can_run)
        self.pause_button.setEnabled(running)
        self.stop_button.setEnabled(running)

    def _on_start(self) -> None:
        if self._program is not None:
            self.start_requested.emit(self._program)

    def _on_pause_resume(self) -> None:
        if self._runner_state == "paused":
            self.resume_requested.emit()
        elif self._runner_state == "running":
            self.pause_requested.emit()
