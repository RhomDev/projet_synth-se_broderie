---
titre: Application Hôte Python & Interface PySide6
date: 2026-12-16
projet: Module Broderie
tags:
  - python
  - pyside6
  - ihm
  - simulateur
  - securite
statut: actif
aliases:
  - Application Python
  - IHM PySide6
---

# Application Hôte Python & Interface PySide6 (`src/python/`)

L'application PC pilote la carte MKS Base V1.4 (ou un simulateur interne) via une architecture modulaire découpée en quatre couches : **communication**, **logique machine & sécurité**, **interface graphique PySide6** et **modélisation cinématique**.

---

## 1. Couche Communication (`src/python/communication/`)

| Fichier | Rôle et principe |
| :--- | :--- |
| `protocol.py` | Encodage et décodage pur (sans I/O) des commandes v1/v2. Définit `MachineStatus`, `DimmerStatus`, `Alarm` (`WATCHDOG`, `RX_ERROR`, `LIMIT_X`, `LIMIT_Y`, `MAINS_LOST`) et les fonctions de parsing de `ok M111 ...` et `ok M141 ...`. |
| `link.py` | Classe `MachineLink` (thread dédié). Garantit **une seule requête en vol**, gère le polling périodique de `M111` (et `M141` si supporté), la détection de perte de liaison (`LinkState.LOST`), la reconnexion et le **bail UI** (`require_lease`) qui coupe le moteur 230 V si l'interface se fige. |
| `simulator.py` | Classe `SimulatedMachine`. Simule fidèlement les firmwares v1 et v2 : cinématique des axes XY, fins de course, fenêtre aiguille périodique, prise d'origine, chien de garde, relais et variateur AC (secteur 50 Hz, rampe, `M140`/`M141`). |
| `serial_transport.py` | Encapsulation `pyserial` à $1\,000\,000\text{ bauds}$ (8N1). |
| `ports.py` | Détection automatique des ports série FTDI (`VID:PID = 0403:6001`). |
| `serial_bridge.py` | Ancien script console historique, non utilisé par l'application graphique. |

---

## 2. Couche Machine & Sécurité (`src/python/machine/`)

| Fichier | Rôle et principe |
| :--- | :--- |
| `state.py` | `MachineModel` : maintient l'état consolidé (`MachineState` : `DISCONNECTED`, `CONNECTING`, `LOST`, `STALE`, `ALARM`, `HOMING`, `V1_DIAGNOSTIC`, `EMBROIDERY`, `MANUAL_READY`, `MOVING`). Marque les mesures comme périmées (`STALE`) passé `stale_after_s`. |
| `safety.py` | **Fonctions pures** de décision (`can_move`, `can_home`, `can_start_sewing`, `check_target`, `check_relative`, `speed_cap`, `soft_bounds`). Règle fondamentale : `M140 S0` (arrêt moteur) n'est jamais bloqué, même liaison perdue. |
| `motion.py` | `MotionController` : traduit les intentions utilisateur en commandes v2 (`M110`, `M112`, `M114`, `M120`–`M123`, `M130`, `M140`), applique les limites de sécurité et expose les signaux Qt (`command_result`, `status_updated`). |
| `gcode.py` | Analyse syntaxique et validation géométrique des fichiers G-code (voir [[Module_Gcode|Module G-code]]). |
| `gcode_runner.py` | Exécution séquentielle ligne par ligne d'un `GcodeProgram` (voir [[Module_Gcode|Module G-code]]). |
| `line_test.py` | `LineTest` : séquence automatisée de test de couture en ligne droite (aller-retour avec mesure de fenêtre aiguille). |
| `config.py` & `units.py` | Chargement/sauvegarde JSON (`config/machine.default.json`) et conversions mm ↔ micropas / unités v1. |

---

## 3. Interface Graphique PySide6 (`src/python/ui/`)

* **`main_window.py`** : Fenêtre principale (`1440×900`), barre de connexion (port série ou `--simulation`), bandeau d'état permanent, bouton **ARRÊT** logiciel (`Échap` → `M110`), onglets de pilotage et gestion des raccourcis clavier.
* **`plate_view.py`** : Vue 2D interactive du plateau XY (limites logicielles, zones interdites, position temps réel de l'aiguille, aperçu complet du motif G-code et tracé parcouru en cours d'exécution).
* **`gcode_panel.py`** : Import de fichiers `.gcode` / `.nc` / `.txt`, affichage des statistiques (nombre de points, longueur, sauts, pauses, erreurs/avertissements) et boutons Démarrer / Pause / Reprendre / Arrêter.
* **`jog_panel.py`** : Contrôle manuel des axes (jog continu, déplacements relatifs/absolus, prise d'origine `M130`, bascule mode manuel/broderie).
* **`sewing_panel.py`** : Pilotage du moteur de couture 230 V AC (curseur 0–100 % en mode variateur AC ou Marche/Arrêt en mode relais, affichage fréquence secteur et état `M141`).
* **`line_panel.py`** : Configuration et exécution du test en ligne droite (`LineTest`).
* **`sensors_panel.py`** : Voyants temps réel des fins de course (`X_min`, `X_max`, `Y_min`, `Y_max`), fenêtre aiguille (`win`), durée `va` et alarmes actives.
* **`settings_dialog.py`** & **`log_panel.py`** : Paramètres machine (courses, pas/mm, vitesses max, zones interdites) et journal des échanges/événements.

---

## 4. Modélisation Cinématique & Tests

* **`algorithms/motion_model.py`** : Modèle dynamique du moteur pas-à-pas `17HS4401` (calcul de $a_{\max}$ en fonction de la masse déplacée, vitesse du coude, planification de profils trapèze/triangle dans la fenêtre temporelle). Voir [[Acceleration_Max_Moteur_17HS4401]].
* **`tests/`** : Suite `unittest` exécutable hors écran (`QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t .`) couvrant le protocole, le simulateur, l'état machine, le moteur de couture et le module G-code.
* **Packaging Windows** : `brodeuse.spec` et `build.bat` (PyInstaller).

---
**Voir aussi :**
* [[Architecture_Logicielle|Architecture Logicielle & Pipeline]]
* [[Module_Gcode|Lecteur & Exécuteur G-code]]
* [[Protocole_Serie|Protocole Série PC ↔ MKS Base]]
