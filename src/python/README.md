# Application Hôte Python (`src/python/`)

Interface graphique **PySide6** de pilotage, supervision et exécution de broderie pour la carte **MKS Base V1.4** (protocole série v1/v2 à 1 000 000 bauds).

## Démarrage et tests

```bash
cd src/python
pip install -r requirements.txt

# Lancer l'application avec la machine simulée
python main.py --simulation

# Lancer toute la suite de tests unitaires
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t .
```

## Organisation des modules

### `communication/` — Liaison série et protocole
* `protocol.py` : Encodage/décodage pur des trames v1 (`M100`–`M102`, `X`/`Y`) et v2 (`M110`–`M141`), structures `MachineStatus`, `DimmerStatus`, `Alarm`.
* `link.py` : `MachineLink`, thread de liaison série (une seule requête en vol, polling `M111`, gestion du bail UI `require_lease` pour la sécurité moteur).
* `simulator.py` : `SimulatedMachine`, simulateur complet des firmwares v1 et v2 (axes XY, fins de course, fenêtre aiguille, variateur AC / relais).
* `serial_transport.py` & `ports.py` : Transport `pyserial` et détection des cartes FTDI (`0403:6001`).
* `serial_bridge.py` : Ancien script conservé pour historique (non utilisé par l'IHM).

### `machine/` — Logique métier, sécurité et G-code
* `state.py` : `MachineModel`, état consolidé de la machine avec détection de péremption des mesures.
* `safety.py` : Règles pures de sécurité (`can_move`, `can_home`, `can_start_sewing`, `check_target`, `speed_cap`).
* `motion.py` : `MotionController`, orchestrateur des déplacements, prise d'origine, mode manuel/broderie et moteur de couture 230 V AC.
* `gcode.py` : Analyseur syntaxique et vérificateur géométrique pour fichiers `.gcode`, `.nc`, `.txt` (support `G0`/`G1`/`G4`/`G28`/`G92`, `M0`/`M1`/`M6`/`M600`, `M3`/`M4`/`M5`, `M2`/`M30`).
* `gcode_runner.py` : `GcodeRunner`, exécuteur ligne par ligne via protocole v2 avec attente d'acquittement (`ok`) et de fin de mouvement (`M111`), gestion pause/reprise et suivi du tracé.
* `line_test.py` : `LineTest`, séquence automatisée de couture en ligne droite.
* `config.py` & `units.py` : Chargement/sauvegarde de configuration (`config/machine.default.json`) et conversions mm ↔ micropas.

### `ui/` — Interface graphique PySide6
* `main_window.py` : Fenêtre principale, bandeau d'état, barre d'outils et arrêt logiciel (`Échap` → `M110`).
* `plate_view.py` : Vue 2D du plateau XY, position temps réel, aperçu et tracé d'exécution G-code.
* `gcode_panel.py` : Import, validation et pilotage d'un fichier G-code externe.
* `jog_panel.py` : Pilotage manuel (jog continu, pas relatifs/absolus, homing).
* `sewing_panel.py` : Commande du moteur de couture 230 V AC (consigne % variateur ou marche/arrêt relais, télémétrie secteur).
* `line_panel.py` : Paramétrage et lancement de la ligne de test.
* `sensors_panel.py` : État des fins de course, fenêtre aiguille et alarmes.
* `settings_dialog.py`, `log_panel.py`, `theme.py`, `widgets.py` : Réglages, journal d'événements, thème et composants réutilisables.

### `algorithms/` — Modélisation cinématique
* `motion_model.py` : Calcul de l'accélération maximale, vitesse du coude et profils trapèze/triangle pour le moteur pas-à-pas 17HS4401.

### `tests/` — Suite de tests `unittest`
* `test_protocol.py`, `test_simulator.py`, `test_machine.py`, `test_step4.py`, `test_sewing_motor.py`, `test_gcode.py`, `test_gcode_runner.py`.

### Packaging
* `brodeuse.spec` et `build.bat` : Configuration PyInstaller pour générer un exécutable Windows.
