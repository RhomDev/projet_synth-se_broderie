---
titre: Module G-code — Analyse, Validation et Exécution
date: 2026-12-16
projet: Module Broderie
tags:
  - python
  - gcode
  - trajectoire
  - ihm
statut: actif
aliases:
  - Module G-code
  - GcodeRunner
---

# Module G-code — Analyse, Validation et Exécution

Le module G-code permet d'importer des fichiers de trajectoire externes (`.gcode`, `.nc`, `.txt`), de vérifier leur compatibilité syntaxique et géométrique avec la brodeuse, de les prévisualiser sur le plateau 2D et de les exécuter ligne par ligne sur la carte MKS Base V1.4.

---

## 1. Analyse et Validation (`src/python/machine/gcode.py`)

Module pur Python (sans dépendance Qt). Il produit un objet immuable `GcodeProgram` contenant la liste des instructions (`steps`), les segments d'aperçu (`PreviewSegment`), les erreurs bloquantes (`errors`), les avertissements (`warnings`) et les métriques du motif (`bounds_mm`, `total_length_mm`, `stitch_count`, `rapid_count`, `pause_count`, `has_homing`).

### Commandes supportées

| Code | Signification | Traduction / Effet |
| :--- | :--- | :--- |
| `G0` / `G1` | Déplacement rapide / linéaire | `MoveCommand` (coordonnées `X`, `Y`, avance `F` optionnelle) |
| `G4` | Temporisation (Dwell) | `DwellCommand` (durée `P` en ms ou `S` en s) |
| `G28` | Prise d'origine | `HomeCommand` (axes `X`, `Y`) |
| `G92` | Décalage d'origine | Prise en compte du décalage de repère |
| `G17`, `G20`, `G21`, `G90`, `G91`, `G94` | Configuration modale | Plan XY, unités pouces/mm, absolu/relatif, avance/min |
| `M3` / `M4` / `M5` | Broche / moteur de couture | `SpindleCommand` (`on=True/False`, `S` optionnel) |
| `M0` / `M1` / `M6` / `M600` | Pause / changement de fil | `PauseCommand` (demande de pause opérateur) |
| `M2` / `M30` | Fin de programme | `ProgramEndCommand` |

### Vérifications effectuées
1. **Syntaxe :** Parenthèses non fermées, sommes de contrôle `*nn`, mots inconnus ou paramètres invalides.
2. **Géométrie (`validate_program_bounds`) :** Vérifie chaque point cible par rapport aux limites logicielles du plateau (`soft_bounds` pour X et Y) et aux zones interdites configurées (`forbidden_zones`).

---

## 2. Exécuteur Séquentiel (`src/python/machine/gcode_runner.py`)

La classe `GcodeRunner(QObject)` pilote l'exécution pas à pas via `MotionController` et `MachineModel`.

### Machine à états et cycle d'exécution
* **États globaux (`state`) :** `idle`, `running`, `paused`.
* **Phases internes (`_phase`) :**
  1. `wait_limits` : envoi de `M121` si la vitesse ou l'accélération change.
  2. `wait_ack` : envoi de la commande (`M123`, `M130`, `M140`) et attente de l'acquittement `Outcome.CONFIRMED` (`ok`).
  3. `wait_motion` : attente de l'arrêt physique de la carte via `M111` (`not status.moving`) avant de passer à l'instruction suivante.
  4. `wait_dwell` : minuterie `QTimer` pour `G4`.
  5. `wait_pause_spindle` : arrêt du moteur de couture avant d'afficher la demande de pause opérateur (`pause_requested`).
* **Signaux émis vers l'IHM :** `progress(index, total, texte)`, `state_changed(state)`, `pause_requested(msg)`, `finished(niveau, msg)`, `trace_point(x_mm, y_mm)`.

---

## 3. Intégration Interface (`gcode_panel.py` & `plate_view.py`)

* **`ui/gcode_panel.py` :** Permet de choisir un fichier, d'inspecter le résumé de validation (erreurs bloquantes vs avertissements) et de piloter l'exécution (Démarrer, Pause, Reprendre, Arrêter).
* **`ui/plate_view.py` :** Affiche en superposition les segments rapides et les segments de couture du motif importé, ainsi que le tracé réel parcouru pendant l'exécution.

---

## 4. Tests Unitaires

* `src/python/tests/test_gcode.py` : tests de parsing, commentaires, checksums, modes absolu/relatif et validation des bornes.
* `src/python/tests/test_gcode_runner.py` : tests d'intégration de l'exécution ligne par ligne avec pause et reprise.

---
**Voir aussi :**
* [[Application_Python_IHM|Application Hôte Python & IHM]]
* [[Protocole_Serie|Protocole Série PC ↔ MKS Base]]
