"""Lecture, validation syntaxique et vérification géométrique de fichiers G-code (.gcode, .nc, .txt).

Ce module est pur Python (aucune dépendance Qt) : il analyse un fichier G-code
généré en externe, vérifie la syntaxe de base et les coordonnées cibles par rapport
aux limites du plateau, puis produit un ``GcodeProgram`` prêt à être prévisualisé
et exécuté ligne par ligne sur la machine.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from .config import AppConfig

SUPPORTED_EXTENSIONS = (".gcode", ".nc", ".txt")

_WORD_RE = re.compile(r"([A-Za-z])([+-]?(?:\d+(?:\.\d*)?|\.\d+))")
_CHECKSUM_RE = re.compile(r"\*(\d+)\s*$")

_MODAL_SETUP_G = {17, 20, 21, 90, 91, 94}
_MOTION_G = {0, 1, 4, 28, 92}


@dataclass(frozen=True)
class GcodeIssue:
    line_no: int
    message: str
    raw: str = ""

    def __str__(self) -> str:
        return f"Ligne {self.line_no} : {self.message}"


@dataclass(frozen=True)
class MoveCommand:
    line_no: int
    raw: str
    rapid: bool
    x_mm: float
    y_mm: float
    feed_mm_min: float | None = None


@dataclass(frozen=True)
class HomeCommand:
    line_no: int
    raw: str
    x: bool = True
    y: bool = True


@dataclass(frozen=True)
class DwellCommand:
    line_no: int
    raw: str
    duration_s: float


@dataclass(frozen=True)
class SpindleCommand:
    line_no: int
    raw: str
    on: bool
    rpm: float | None = None


@dataclass(frozen=True)
class PauseCommand:
    line_no: int
    raw: str
    code: str
    message: str = ""


@dataclass(frozen=True)
class ProgramEndCommand:
    line_no: int
    raw: str
    code: str


GcodeStep = Union[
    MoveCommand,
    HomeCommand,
    DwellCommand,
    SpindleCommand,
    PauseCommand,
    ProgramEndCommand,
]


@dataclass(frozen=True)
class PreviewSegment:
    x0: float
    y0: float
    x1: float
    y1: float
    rapid: bool
    line_no: int


@dataclass(frozen=True)
class GcodeProgram:
    path: Path | None
    steps: tuple[GcodeStep, ...]
    segments: tuple[PreviewSegment, ...]
    errors: tuple[GcodeIssue, ...]
    warnings: tuple[GcodeIssue, ...]
    bounds_mm: tuple[float, float, float, float] | None
    total_length_mm: float
    stitch_count: int
    rapid_count: int
    pause_count: int
    has_homing: bool
    starts_with_homing: bool

    @property
    def valid(self) -> bool:
        return len(self.errors) == 0 and len(self.steps) > 0


def _strip_comments_and_checksum(line: str, line_no: int) -> tuple[str, str, GcodeIssue | None]:
    """Retire les commentaires ``;`` et ``(...)`` ainsi que le checksum ``*nn`` éventuel."""
    comments: list[str] = []
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == ";":
            tail = line[i + 1 :].strip()
            if tail:
                comments.append(tail)
            break
        if ch == "(":
            end = line.find(")", i + 1)
            if end < 0:
                return "", "", GcodeIssue(line_no, "parenthèse '(' non fermée", line.strip())
            inner = line[i + 1 : end].strip()
            if inner:
                comments.append(inner)
            i = end + 1
            continue
        if ch == ")":
            return "", "", GcodeIssue(line_no, "parenthèse ')' inattendue", line.strip())
        out.append(ch)
        i += 1

    code_part = "".join(out).strip()
    if "*" in code_part:
        m = _CHECKSUM_RE.search(code_part)
        if not m:
            return "", "", GcodeIssue(line_no, "somme de contrôle '*' mal formée", line.strip())
        body = code_part[: m.start()].rstrip()
        expected = int(m.group(1))
        actual = 0
        for b in body.encode("ascii", errors="replace"):
            actual ^= b
        if actual != expected:
            return "", "", GcodeIssue(
                line_no,
                f"somme de contrôle invalide (*{expected}, attendu *{actual})",
                line.strip(),
            )
        code_part = body

    return code_part, " — ".join(comments), None


def _tokenize_words(code_part: str, line_no: int, raw: str) -> tuple[list[tuple[str, float]], GcodeIssue | None]:
    """Découpe une ligne nettoyée en paires ``(LETTRE, valeur)`` (gère aussi l'absence d'espaces)."""
    compact = "".join(code_part.split())
    if not compact:
        return [], None
    words: list[tuple[str, float]] = []
    pos = 0
    length = len(compact)
    while pos < length:
        m = _WORD_RE.match(compact, pos)
        if not m:
            return [], GcodeIssue(line_no, f"syntaxe G-code invalide près de {compact[pos:]!r}", raw)
        letter = m.group(1).upper()
        try:
            value = float(m.group(2))
        except ValueError:
            return [], GcodeIssue(line_no, f"nombre invalide pour {letter}", raw)
        if not math.isfinite(value):
            return [], GcodeIssue(line_no, f"valeur non finie pour {letter}", raw)
        words.append((letter, value))
        pos = m.end()
    return words, None


def _as_int_code(value: float) -> int | None:
    rounded = round(value)
    if abs(value - rounded) > 1e-6:
        return None
    return int(rounded)


def parse_gcode(text: str, path: Path | None = None, start_x_mm: float = 0.0, start_y_mm: float = 0.0) -> GcodeProgram:
    """Analyse le contenu texte d'un fichier G-code et construit un ``GcodeProgram``."""
    steps: list[GcodeStep] = []
    segments: list[PreviewSegment] = []
    errors: list[GcodeIssue] = []
    warnings: list[GcodeIssue] = []

    absolute = True
    unit_scale = 1.0  # G21 mm par défaut ; G20 = 25.4
    modal_motion: int | None = 1  # G1 par défaut si coordonnées seules
    modal_feed: float | None = None
    cur_x = float(start_x_mm)
    cur_y = float(start_y_mm)
    offset_x = 0.0
    offset_y = 0.0

    xmin = ymin = math.inf
    xmax = ymax = -math.inf
    total_length = 0.0
    stitch_count = 0
    rapid_count = 0
    pause_count = 0
    has_homing = False
    starts_with_homing = False
    seen_motion = False
    warned_z = False
    warned_spindle_rpm = False

    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        raw = raw_line.strip()
        if not raw:
            continue
        code_part, comment, err = _strip_comments_and_checksum(raw_line, line_no)
        if err is not None:
            errors.append(err)
            continue
        if not code_part or code_part == "%":
            continue

        words, tok_err = _tokenize_words(code_part, line_no, raw)
        if tok_err is not None:
            errors.append(tok_err)
            continue
        if not words:
            continue

        # Numéro de ligne N... optionnel en tête
        if words[0][0] == "N":
            n_val = _as_int_code(words[0][1])
            if n_val is None or n_val < 0:
                errors.append(GcodeIssue(line_no, "numéro de ligne N invalide", raw))
                continue
            words = words[1:]
            if not words:
                continue

        g_codes: list[int] = []
        m_codes: list[int] = []
        params: dict[str, float] = {}
        line_ok = True
        for letter, val in words:
            if letter == "G":
                code = _as_int_code(val)
                if code is None or code < 0:
                    errors.append(GcodeIssue(line_no, f"code G invalide : G{val:g}", raw))
                    line_ok = False
                    break
                g_codes.append(code)
            elif letter == "M":
                code = _as_int_code(val)
                if code is None or code < 0:
                    errors.append(GcodeIssue(line_no, f"code M invalide : M{val:g}", raw))
                    line_ok = False
                    break
                m_codes.append(code)
            else:
                if letter in params:
                    errors.append(GcodeIssue(line_no, f"paramètre {letter} dupliqué sur la même ligne", raw))
                    line_ok = False
                    break
                params[letter] = val
        if not line_ok:
            continue

        # Validation des paramètres connus
        allowed_params = {"X", "Y", "Z", "F", "P", "S", "T"}
        unknown_params = [k for k in params if k not in allowed_params]
        if unknown_params:
            errors.append(
                GcodeIssue(line_no, f"paramètre(s) non supporté(s) : {', '.join(unknown_params)}", raw)
            )
            continue

        if "F" in params:
            if params["F"] <= 0:
                errors.append(GcodeIssue(line_no, f"vitesse F invalide ({params['F']:g} <= 0)", raw))
                continue
            modal_feed = params["F"] * unit_scale

        # Codes G modaux de configuration
        primary_g: int | None = None
        for g in g_codes:
            if g in _MODAL_SETUP_G:
                if g == 20:
                    unit_scale = 25.4
                elif g == 21:
                    unit_scale = 1.0
                elif g == 90:
                    absolute = True
                elif g == 91:
                    absolute = False
            elif g in _MOTION_G:
                if primary_g is not None:
                    errors.append(GcodeIssue(line_no, f"plusieurs commandes G sur une ligne (G{primary_g}, G{g})", raw))
                    line_ok = False
                    break
                primary_g = g
            else:
                errors.append(GcodeIssue(line_no, f"commande non supportée : G{g}", raw))
                line_ok = False
                break
        if not line_ok:
            continue

        if len(m_codes) > 1:
            errors.append(GcodeIssue(line_no, "plusieurs commandes M sur la même ligne", raw))
            continue
        primary_m = m_codes[0] if m_codes else None
        if primary_g is not None and primary_m is not None:
            errors.append(GcodeIssue(line_no, f"combinaison G{primary_g} et M{primary_m} sur une ligne", raw))
            continue

        # Exécution des codes M
        if primary_m is not None:
            if primary_m in (0, 1, 6, 600):
                pause_count += 1
                if primary_m == 6 and "T" in params:
                    msg = f"Changement de fil / outil T{int(round(params['T']))}" + (f" ({comment})" if comment else "")
                elif primary_m == 600:
                    msg = "Changement de fil (M600)" + (f" : {comment}" if comment else "")
                else:
                    msg = comment or f"Pause programme (M{primary_m})"
                steps.append(PauseCommand(line_no, raw, f"M{primary_m}", msg))
            elif primary_m in (2, 30):
                steps.append(ProgramEndCommand(line_no, raw, f"M{primary_m}"))
            elif primary_m == 3:
                rpm = params.get("S")
                if rpm is not None and not warned_spindle_rpm:
                    warnings.append(
                        GcodeIssue(
                            line_no,
                            "paramètre S sur M3 ignoré : la vitesse du moteur de couture se règle à la main",
                            raw,
                        )
                    )
                    warned_spindle_rpm = True
                steps.append(SpindleCommand(line_no, raw, on=True, rpm=rpm))
            elif primary_m == 5:
                steps.append(SpindleCommand(line_no, raw, on=False))
            else:
                errors.append(GcodeIssue(line_no, f"commande non supportée : M{primary_m}", raw))
            continue

        # Exécution des codes G d'action
        if primary_g == 28:
            hx = "X" in params or ("X" not in params and "Y" not in params)
            hy = "Y" in params or ("X" not in params and "Y" not in params)
            if not seen_motion and hx and hy:
                starts_with_homing = True
            seen_motion = True
            has_homing = True
            if hx:
                cur_x = 0.0
                offset_x = 0.0
            if hy:
                cur_y = 0.0
                offset_y = 0.0
            steps.append(HomeCommand(line_no, raw, x=hx, y=hy))
            continue

        if primary_g == 4:
            if "P" in params and "S" in params:
                errors.append(GcodeIssue(line_no, "G4 : utiliser P (ms) ou S (s), pas les deux", raw))
                continue
            if "P" in params:
                dur = params["P"] / 1000.0
            elif "S" in params:
                dur = params["S"]
            else:
                errors.append(GcodeIssue(line_no, "G4 : durée P (ms) ou S (s) requise", raw))
                continue
            if dur < 0:
                errors.append(GcodeIssue(line_no, "G4 : durée négative interdite", raw))
                continue
            steps.append(DwellCommand(line_no, raw, dur))
            continue

        if primary_g == 92:
            if "X" not in params and "Y" not in params:
                offset_x = cur_x
                offset_y = cur_y
            else:
                if "X" in params:
                    offset_x = cur_x - params["X"] * unit_scale
                if "Y" in params:
                    offset_y = cur_y - params["Y"] * unit_scale
            continue

        # Mouvement G0 / G1 (ou implicite si coordonnées XY sans code G)
        is_coord_line = primary_g in (0, 1) or (primary_g is None and ("X" in params or "Y" in params or "Z" in params or "F" in params))
        if not is_coord_line:
            continue  # ligne contenant uniquement G90/G21/G17/G94

        if primary_g in (0, 1):
            modal_motion = primary_g
        if modal_motion is None:
            errors.append(GcodeIssue(line_no, "aucun mode de déplacement actif (G0/G1)", raw))
            continue

        if "Z" in params and not warned_z:
            warnings.append(GcodeIssue(line_no, "axe Z ignoré (machine 2 axes XY)", raw))
            warned_z = True

        if "X" not in params and "Y" not in params:
            continue  # ex. "G1 F1200" ou mouvement Z seul

        rapid = modal_motion == 0
        if absolute:
            tx = params["X"] * unit_scale + offset_x if "X" in params else cur_x
            ty = params["Y"] * unit_scale + offset_y if "Y" in params else cur_y
        else:
            tx = cur_x + (params["X"] * unit_scale if "X" in params else 0.0)
            ty = cur_y + (params["Y"] * unit_scale if "Y" in params else 0.0)

        seen_motion = True
        dx = tx - cur_x
        dy = ty - cur_y
        dist = math.hypot(dx, dy)
        if dist > 0:
            segments.append(PreviewSegment(cur_x, cur_y, tx, ty, rapid=rapid, line_no=line_no))
            if not rapid:
                total_length += dist
        if rapid:
            rapid_count += 1
        else:
            stitch_count += 1

        xmin = min(xmin, cur_x, tx)
        ymin = min(ymin, cur_y, ty)
        xmax = max(xmax, cur_x, tx)
        ymax = max(ymax, cur_y, ty)
        cur_x, cur_y = tx, ty
        steps.append(MoveCommand(line_no, raw, rapid=rapid, x_mm=tx, y_mm=ty, feed_mm_min=modal_feed))

    if not steps and not errors:
        errors.append(GcodeIssue(1, "aucune instruction exécutable dans le fichier"))

    bounds = (xmin, ymin, xmax, ymax) if math.isfinite(xmin) else None
    return GcodeProgram(
        path=path,
        steps=tuple(steps),
        segments=tuple(segments),
        errors=tuple(errors),
        warnings=tuple(warnings),
        bounds_mm=bounds,
        total_length_mm=total_length,
        stitch_count=stitch_count,
        rapid_count=rapid_count,
        pause_count=pause_count,
        has_homing=has_homing,
        starts_with_homing=starts_with_homing,
    )


def load_gcode_file(path: str | Path, start_x_mm: float = 0.0, start_y_mm: float = 0.0) -> GcodeProgram:
    """Charge un fichier ``.gcode``, ``.nc`` ou ``.txt`` depuis le disque et le parse."""
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    return parse_gcode(text, path=p, start_x_mm=start_x_mm, start_y_mm=start_y_mm)


def _soft_bounds(cfg: AppConfig, axis: str) -> tuple[float, float] | None:
    travel = cfg.axis(axis).travel_mm
    if travel is None:
        return None
    m = cfg.limits.soft_margin_mm
    return (m, travel - m)


def validate_program_bounds(program: GcodeProgram, cfg: AppConfig) -> list[str]:
    """Vérifie que toutes les cibles restent dans les limites logicielles et hors zones interdites."""
    bx = _soft_bounds(cfg, "X")
    by = _soft_bounds(cfg, "Y")
    if bx is None or by is None:
        return ["Courses X/Y inconnues : mesurez-les ou configurez-les dans Paramètres › Axes."]
    issues: list[str] = []
    x_lo, x_hi = bx
    y_lo, y_hi = by
    for step in program.steps:
        if not isinstance(step, MoveCommand):
            continue
        if not (x_lo <= step.x_mm <= x_hi):
            issues.append(
                f"Ligne {step.line_no} : X = {step.x_mm:.2f} mm hors limites ({x_lo:.2f} à {x_hi:.2f} mm)"
            )
        if not (y_lo <= step.y_mm <= y_hi):
            issues.append(
                f"Ligne {step.line_no} : Y = {step.y_mm:.2f} mm hors limites ({y_lo:.2f} à {y_hi:.2f} mm)"
            )
        for zone in cfg.view.forbidden_zones:
            if zone.contains(step.x_mm, step.y_mm):
                issues.append(
                    f"Ligne {step.line_no} : ({step.x_mm:.2f}, {step.y_mm:.2f}) dans la zone interdite « {zone.name} »"
                )
        if len(issues) >= 10:
            issues.append("… d'autres points sont également hors limites.")
            break
    return issues
