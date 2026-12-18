"""Tests du parseur et du validateur G-code (sans dépendance Qt)."""
import tempfile
import unittest
from pathlib import Path

from machine.config import AppConfig, ZoneConfig
from machine.gcode import (
    DwellCommand,
    HomeCommand,
    MoveCommand,
    PauseCommand,
    ProgramEndCommand,
    SpindleCommand,
    load_gcode_file,
    parse_gcode,
    validate_program_bounds,
)


class GcodeParserTest(unittest.TestCase):
    def test_valid_embroidery_program_and_modal_rules(self):
        src = """
        %
        (En-tete broderie)
        G21 G90 G17 ; mm et absolu
        G28
        M3 S600 ; demarre le moteur
        G0 X10 Y20 F1200
        G1 X12.5 Y20 F600
        X15 Y22.5 ; G1 modal
        G91
        G1 X2.5 Y-2.5
        G90
        M6 T2 (Fil bleu)
        G4 P250
        M5
        M30
        %
        """
        prog = parse_gcode(src)
        self.assertTrue(prog.valid, [str(e) for e in prog.errors])
        self.assertTrue(prog.starts_with_homing)
        self.assertTrue(prog.has_homing)
        self.assertEqual(prog.rapid_count, 1)
        self.assertEqual(prog.stitch_count, 3)
        self.assertEqual(prog.pause_count, 1)
        self.assertEqual(len(prog.warnings), 1)  # M3 S600 avertissement

        moves = [s for s in prog.steps if isinstance(s, MoveCommand)]
        self.assertEqual(len(moves), 4)
        self.assertTrue(moves[0].rapid)
        self.assertAlmostEqual(moves[0].x_mm, 10.0)
        self.assertAlmostEqual(moves[0].y_mm, 20.0)
        self.assertAlmostEqual(moves[2].x_mm, 15.0)
        self.assertAlmostEqual(moves[2].y_mm, 22.5)
        self.assertAlmostEqual(moves[3].x_mm, 17.5)
        self.assertAlmostEqual(moves[3].y_mm, 20.0)

        self.assertIsInstance(prog.steps[0], HomeCommand)
        self.assertIsInstance(prog.steps[1], SpindleCommand)
        self.assertTrue(prog.steps[1].on)
        pause = [s for s in prog.steps if isinstance(s, PauseCommand)][0]
        self.assertIn("T2", pause.message)
        self.assertIn("Fil bleu", pause.message)
        dwell = [s for s in prog.steps if isinstance(s, DwellCommand)][0]
        self.assertAlmostEqual(dwell.duration_s, 0.25)
        self.assertIsInstance(prog.steps[-1], ProgramEndCommand)

    def test_compact_words_inches_and_g92(self):
        src = "G20 G90\nN10 G1X1Y2F60\nG21\nG92 X0 Y0\nG1 X5 Y-3\n"
        prog = parse_gcode(src)
        self.assertTrue(prog.valid, [str(e) for e in prog.errors])
        moves = [s for s in prog.steps if isinstance(s, MoveCommand)]
        self.assertAlmostEqual(moves[0].x_mm, 25.4)
        self.assertAlmostEqual(moves[0].y_mm, 50.8)
        self.assertAlmostEqual(moves[0].feed_mm_min, 60 * 25.4)
        self.assertAlmostEqual(moves[1].x_mm, 30.4)
        self.assertAlmostEqual(moves[1].y_mm, 47.8)

    def test_syntax_errors_detected(self):
        for bad in (
            "G1 X10 Y",
            "G1 X10 X20",
            "G2 X10 Y10 I5 J0",
            "G1 X10 (commentaire non ferme",
            "G1 X10 F0",
            "G4",
            "BONJOUR",
            "G1 X10*99",
        ):
            prog = parse_gcode(bad)
            self.assertFalse(prog.valid, f"Aurait dû échouer : {bad!r}")
            self.assertGreater(len(prog.errors), 0)

    def test_valid_checksum(self):
        body = "N1 G1 X10 Y20"
        csum = 0
        for b in body.encode("ascii"):
            csum ^= b
        prog = parse_gcode(f"{body}*{csum}\n")
        self.assertTrue(prog.valid, [str(e) for e in prog.errors])

    def test_load_extensions(self):
        prog = parse_gcode("G1 X10 Y10\nM2\n")
        self.assertTrue(prog.valid)
        with tempfile.TemporaryDirectory() as d:
            for ext in (".gcode", ".nc", ".txt"):
                p = Path(d) / f"motif{ext}"
                p.write_text("G1 X10 Y10\nM2\n", encoding="utf-8")
                loaded = load_gcode_file(p)
                self.assertTrue(loaded.valid)
                self.assertEqual(loaded.path, p)

    def test_bounds_and_forbidden_zone_validation(self):
        cfg = AppConfig()
        cfg.x.travel_mm = 200.0
        cfg.y.travel_mm = 150.0
        cfg.view.forbidden_zones = [ZoneConfig("pied", 40.0, 40.0, 20.0, 20.0)]

        ok_prog = parse_gcode("G1 X10 Y10\nG1 X190 Y140\n")
        self.assertEqual(validate_program_bounds(ok_prog, cfg), [])

        bad_prog = parse_gcode("G1 X199.5 Y10\nG1 X50 Y50\n")
        issues = validate_program_bounds(bad_prog, cfg)
        self.assertEqual(len(issues), 2)
        self.assertIn("hors limites", issues[0])
        self.assertIn("pied", issues[1])


if __name__ == "__main__":
    unittest.main()
