---
titre: Firmware Arduino (ATmega2560 / MKS Base V1.4)
date: 2026-12-16
projet: Module Broderie
tags:
  - firmware
  - arduino
  - atmega2560
  - mks_base
  - variateur_ac
  - temps_reel
statut: actif
aliases:
  - Firmware Arduino
  - controle_moteur_v2_1
  - controle_moteur_v2
---

# Firmware Arduino — MKS Base V1.4 (ATmega2560)

Ce document détaille l'architecture interne des firmwares embarqués situés dans `src/arduino/`, leur fonctionnement temps réel et le rôle de chaque sketch de test.

---

## 1. Cartographie des Firmwares et Sketches (`src/arduino/`)

| Dossier | Rôle | Moteur de couture | État |
| :--- | :--- | :--- | :--- |
| `controle_moteur_v2_1/` | **Firmware v2.1 complet** | Variateur AC à découpe de phase (`H11AA1` + `MOC3021M`) | Actuel (prêt pour essais) |
| `controle_moteur_v2/` | **Firmware v2 (mode relais)** | Relais tout-ou-rien sur `PD2` (`D19`) | Compilé, validé en simulation |
| `controle_moteur_step/` | **Firmware v1** | Non géré | Version historique de repli |
| `test_moc_h11A1_Atmega/` | Test unitaire variateur AC (AVR pur) | `H11AA1` (`PD3`) + `MOC3021M` (`PC6`) | Validé sur ATmega2560 |
| `test_moc_h11A1/` | Prototype variateur AC sur ESP32 | `PIN_ZERO_CROSS=34`, `PIN_TRIAC=16` | Prototype |
| `pilotage_variateur/` | Essais initiaux RobotDyn (`D2`/`D3`) | Module RobotDyn | Archivé (conflit broches X) |
| `detection_aiguille/` & `test_H21A1/` | Essais fourche optique `H21A1` | — | Archivé |
| `pilotage_stepper/` & `sketch_controle_moteur_step/` | Essais unitaires moteurs X/Y | — | Outils de test |

---

## 2. Architecture Temps Réel (`controle_moteur_v2_1.ino`)

Le firmware repose sur une séparation stricte entre les **routines d'interruption (ISR)** à haute priorité et la **boucle principale `loop()`** cadencée à $1\text{ kHz}$ pour la planification.

### 2.1 Brochage sur MKS Base V1.4

| Signal | Port AVR | Broche Arduino | Sens | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **X STEP / DIR** | `PF0` / `PF1` | `D54` / `D55` | Sortie | Driver A4982 axe X ($1/16$ pas) |
| **Y STEP / DIR** | `PF6` / `PF7` | `D60` / `D61` | Sortie | Driver A4982 axe Y ($1/16$ pas) |
| **Capteurs aiguille (TCST2300)** | `PB2` / `PB0` | `D51` / `D53` | Entrée | **Sans pull-up interne** (pull-up externe $33\text{ k}\Omega$) |
| **Voyant fenêtre aiguille** | `PC4` | `D33` | Sortie | LED témoin (`PC6` est réaffecté au TRIAC) |
| **Zero-Cross secteur (H11AA1)** | `PD3` (`INT3`) | `D18` | Entrée | Front descendant, pull-down externe $10\text{ k}\Omega$ |
| **Gâchette opto-triac (MOC3021M)** | `PC6` | `D31` | Sortie | **Active-low** (`0 V` = allumé, `5 V` = éteint) |

### 2.2 Génération des pas X/Y (Timer 2 à $25\text{ kHz}$)

* Le **Timer 2** déclenche une interruption toutes les $40\ \mu\text{s}$ ($25\text{ kHz}$).
* Chaque axe utilise un **accumulateur de phase 16 bits** (`acc_X`, `acc_Y`) : à chaque tick, la vitesse (`0..32768`) est ajoutée ; un débordement (`overflow`) génère une impulsion `STEP` et incrémente/décrémente le compteur de position `int32_t` (`pos_X`, `pos_Y`).
* La fréquence maximale est donc de $25\,000\ \mu\text{pas/s}$ pour `vitesse = 32768`.
* **Conditions d'émission d'un pas** :
  1. Vitesse $> 0$ et aucune alarme bloquante (`AL_WATCHDOG | AL_RX_ERROR`).
  2. Fin de course du sens demandé non atteinte (`endstop_*`).
  3. **Mode broderie (`mode_manuel == false`)** : fenêtre aiguille ouverte (`win == 1`). En **mode manuel (`M112 S1`)**, les pas sont émis à tout moment.
* **Arrêt exact sur cible** : lors des déplacements comptés (`M122`, `M123`), `stop_arme` compare `pos` à `stop_pos` directement dans l'ISR pour garantir une erreur de $0$ micropas.

### 2.3 Tâche de planification à $1\text{ kHz}$ dans `loop()`

Un diviseur dans Timer 2 lève `tick_1khz` toutes les millisecondes. Dans `loop()`, la fonction `tache_1khz()` gère :
* **Rampes d'accélération** (`MODE_SPEED` / `M120`) : calculées en virgule fixe `Q15` selon le paramètre `A` ($\mu\text{pas/s}^2$).
* **Profils trapézoïdaux / triangulaires** (`MODE_MOVE` / `M122`, `M123`) : phase d'accélération, palier à `V_max`, puis décélération déclenchée lorsque $\text{reste} \le \frac{v^2}{2a}$ avec vitesse plancher `V_MIN_UNITS = 64` ($\approx 0{,}6\text{ mm/s}$).
* **Automate de prise d'origine (`M130`)** : approche rapide vers `X_min`/`Y_min` (`HOME_SEEK`), puis recul lent jusqu'au relâchement du fin de course (`HOME_BACKOFF`) et mise à zéro de la position.
* **Chien de garde (`M113`)** : si aucune ligne valide n'est reçue pendant `T` ms alors qu'un axe bouge ou que le moteur de couture est actif, arrêt immédiat des axes et coupure du moteur de couture (`AL_WATCHDOG`).

### 2.4 Variateur AC à découpe de phase (Timer 1)

* **Timer 1 en mode CTC** (prescaler 8 → $1\text{ tick} = 0{,}5\ \mu\text{s}$) : dédié au retard d'amorçage du TRIAC.
* **Détection passage à zéro (`INT3` sur `PD3`)** : à chaque front descendant ($100\text{ Hz}$), recharge Timer 1 avec le délai calculé :
  * $400\ \mu\text{s}$ à $100\,\%$ (`MOT_MIN_DELAY_TICKS`),
  * $9\,400\ \mu\text{s}$ à $0\,\%$ (`MOT_MAX_DELAY_TICKS`).
* **Impulsion de gâchette** : `MOC_ON()` (`PC6 = 0 V`) pendant $50\ \mu\text{s}$, puis `MOC_OFF()` (`PC6 = 5 V`).
* **Rampe moteur** : variation de $\pm 1\,\%$ toutes les $20\text{ ms}$ ($50\,\%/\text{s}$) à la montée/descente ; coupure immédiate sur `M140 S0`, `M110`, perte secteur (`al |= 0x10`) ou alarme bloquante.

---

## 3. Mode Relais (`controle_moteur_v2.ino`)

Identique sur toute la gestion des axes $X/Y$ et du protocole v1/v2, mais remplace le variateur AC par une commande tout-ou-rien sur **`PD2` (`D19`, connecteur `Z+`)** :
* La constante de compilation `RELAIS_ACTIF_HAUT` (actuellement `1`) doit correspondre au module relais utilisé.
* `relais_arret()` est appelé en tout début de `setup()` avant même le passage de `PD2` en sortie.

---
**Voir aussi :**
* [[Protocole_Serie|Protocole Série PC ↔ MKS Base]]
* [[Module_Variateur_AC|Variateur AC & Découpe de Phase]]
* [[Capteur_Optique_TCST2300|Capteurs Optiques TCST2300]]
