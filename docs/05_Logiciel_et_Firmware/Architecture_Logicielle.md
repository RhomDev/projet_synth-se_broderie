---
titre: Architecture Logicielle & Pipeline Numérique
date: 2026-12-16
projet: Module Broderie
tags:
  - logiciel
  - firmware
  - python
  - arduino
  - gcode
  - pyside6
statut: actif
aliases:
  - Architecture Logicielle
  - Pipeline Numérique
---

# Architecture Logicielle & Pipeline Numérique

## 1. Vue d'Ensemble du Flux de Données

Le système de broderie repose sur une séparation nette entre l'ordinateur hôte (interface **PySide6**, lecture/validation G-code, sécurité et supervision) et le microcontrôleur embarqué (**ATmega2560** sur carte **MKS Base V1.4**) qui gère le temps réel strict.

```
   [ Fichier G-code externe ] (.gcode / .nc / .txt)
            |
            v
   [ Analyse & Validation : `src/python/machine/gcode.py` ]
   - Parsing des commandes G0, G1, G4, G28, G92, M0/M1/M6/M600, M3/M4/M5, M2/M30
   - Vérification géométrique par rapport aux limites du plateau
            |
            v
   [ Exécuteur & Contrôleur : `GcodeRunner` / `MotionController` ]
   - Traduction en commandes protocole v2 (`M121`, `M123`, `M130`, `M140`)
   - Envoi séquentiel avec attente d'acquittement (`ok`) et fin de mouvement (`M111`)
            |
            v
   [ Liaison Série : `src/python/communication/link.py` ]
   - Thread dédié, une seule requête en vol, bail UI + chien de garde (`M113`)
   - USB Série 1 000 000 bauds (8N1)
            |
            v
   [ Firmware Arduino / ATmega2560 : `src/arduino/controle_moteur_v2_1/` ]
   - Interpréteur v1 (`X`/`Y`, `M100`–`M102`) & v2 (`M110`–`M141`)
   - Génération de pas X/Y (Timer 2 à 25 kHz) + rampes et profils (tâche 1 kHz)
   - Synchronisation matérielle sur les capteurs optiques TCST2300 (`D51` / `D53`)
   - Pilotage du moteur de couture 230 V AC (variateur TRIAC ou relais)
```

---

## 2. Cœur Embarqué (Arduino / ATmega2560)

Situé dans [`src/arduino/`](file:///home/rhomdev/Documents/Ecole/2026-27/projet_synth-se_broderie/src/arduino/), le firmware est décliné en plusieurs versions :

* **`controle_moteur_v2_1/controle_moteur_v2_1.ino` (Firmware v2 + Variateur AC) :**
  * **Génération des pas (Timer 2 à 25 kHz) :** Accumulateurs 16 bits pour les axes $X$ (`PF0`/`PF1`) et $Y$ (`PF6`/`PF7`), comptage de position `int32_t`, respect des fins de course et de la fenêtre d'autorisation aiguille (en mode broderie).
  * **Tâche à 1 kHz dans `loop()` :** Calcul des rampes d'accélération, profils trapézoïdaux (`M122`, `M123`), automate de prise d'origine (`M130`), chien de garde (`M113`).
  * **Variateur AC à découpe de phase (Timer 1, mode CTC 0,5 µs/tick) :** Détection du passage à zéro secteur via H11AA1 sur `PD3 / INT3 / D18` (front descendant, pull-down externe $10\text{ k}\Omega$), amorçage du MOC3021M sur `PC6 / D31` (active-low), rampe de consigne `M140 S0..100` et télémétrie `M141`.
  * **Capteurs optiques TCST2300 :** Entrées `D51` / `D53` configurées **sans pull-up interne** (résistances externes $33\text{ k}\Omega$).
* **`controle_moteur_v2/controle_moteur_v2.ino` (Firmware v2 + Relais) :**
  * Même base v2 pour les axes $X/Y$, avec commande tout-ou-rien du moteur de couture par relais sur `PD2 / D19` (`M140 S0` / `M140 S1`).
* **`controle_moteur_step/` :** Firmware v1 historique conservé pour référence.
* **Sketches de test :** `test_moc_h11A1/`, `test_moc_h11A1_Atmega/`, `pilotage_variateur/`, `detection_aiguille/`, `pilotage_stepper/`.

La spécification complète des trames et codes d'erreur est documentée dans [[Protocole_Serie|Protocole Série]].

---

## 3. Application Hôte Python (`src/python/`)

L'application graphique est développée en **Python** avec **PySide6** (`src/python/main.py`). Elle peut être lancée sur la carte réelle ou en mode simulé (`python main.py --simulation`).

### Architecture des modules

* **`communication/` :**
  * `protocol.py` : Encodage et décodage pur des trames v1 et v2 (`MachineStatus`, `DimmerStatus`, `Alarm`, `Command`).
  * `link.py` : `MachineLink`, thread de communication série assurant une seule requête en vol, le polling `M111`, la gestion des timeouts et le bail de sécurité UI (`require_lease`).
  * `simulator.py` : `SimulatedMachine`, simulateur complet des firmwares v1 et v2 (axes, fins de course, fenêtre aiguille, variateur AC / relais).
  * `serial_transport.py` & `ports.py` : Couche transport `pyserial` et détection des ports FTDI (`0403:6001`).
  * *(Obsolète)* `serial_bridge.py` : Ancien script conservé pour historique, non utilisé par l'IHM.

* **`machine/` :**
  * `state.py` : `MachineModel`, état consolidé de la machine déduit de la liaison et des réponses `M111`/`M141`, avec détection de péremption des mesures.
  * `safety.py` : Règles pures de sécurité (`can_move`, `can_home`, `can_start_sewing`, `check_target`, `speed_cap`).
  * `motion.py` : `MotionController`, orchestrateur des intentions de mouvement, prise d'origine, mode manuel/broderie et moteur de couture.
  * `gcode.py` : Lecteur, validateur syntaxique et vérificateur géométrique de fichiers G-code (`.gcode`, `.nc`, `.txt`).
  * `gcode_runner.py` : `GcodeRunner`, exécuteur ligne par ligne avec gestion de pause/reprise et suivi de progression.
  * `line_test.py` : `LineTest`, séquence automatisée de test de couture en ligne droite.
  * `config.py` & `units.py` : Configuration persistante et conversions mm ↔ micropas.

* **`ui/` :**
  * `main_window.py` : Fenêtre principale, bandeau d'état permanent, bouton d'ARRÊT logiciel (`Échap` → `M110`).
  * `plate_view.py` : Vue 2D interactive du plateau XY, position courante, aperçu et tracé G-code.
  * `gcode_panel.py` : Import, validation et pilotage d'exécution de fichiers G-code.
  * `jog_panel.py` : Pilotage manuel (jog continu, pas relatifs/absolus, prise d'origine).
  * `sewing_panel.py` : Commande du moteur de couture 230 V AC (variateur % ou relais) et télémétrie secteur.
  * `line_panel.py` : Paramétrage et lancement de la ligne de test.
  * `sensors_panel.py` : Visualisation des fins de course, fenêtre aiguille et état machine.
  * `settings_dialog.py` & `log_panel.py` : Réglages machine et journal d'événements.

* **`algorithms/` :**
  * `motion_model.py` : Modèle cinématique et dynamique du moteur pas-à-pas 17HS4401 (calcul de $a_{\max}$, profils trapèze/triangle dans la fenêtre temporelle).

* **`tests/` :**
  * Suite de tests `unittest` (`test_protocol.py`, `test_simulator.py`, `test_machine.py`, `test_step4.py`, `test_sewing_motor.py`, `test_gcode.py`, `test_gcode_runner.py`).

### Lancer l'application et les tests

```bash
cd src/python
pip install -r requirements.txt

# Lancer l'interface en simulation
python main.py --simulation

# Exécuter la suite de tests
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t .
```

---
**Voir aussi :**
* [[Protocole_Serie|Protocole Série PC ↔ MKS Base]]
* [[Carte_MKS_Base_V1_4|Carte MKS Base V1.4]]
* [[Capteur_Optique_TCST2300|Capteurs Optiques TCST2300]]
* [[Module_Variateur_AC|Variateur AC & Moteur de Couture]]
