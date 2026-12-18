---
titre: Carte de Commande MKS Base V1.4
date: 2026-09-29
projet: Module Broderie
tags:
  - electronique
  - mks_base
  - microcontroleur
  - arduino
  - moteurs_pas_a_pas
  - cnc
statut: valide
aliases:
  - carte_de_commande_mks_base_v1_4
  - MKS Base V1.4
  - MKS Base
---

# Carte de Commande MKS Base V1.4

## 📌 Présentation Générale
La **MKS Base V1.4** constitue le centre névralgique (carte mère) de la brodeuse numérique. Cette carte intègre sur un même circuit imprimé un microcontrôleur équivalent à un **Arduino Mega 2560** et 5 contrôleurs de puissance (drivers) pour moteurs pas-à-pas (compatibles A4982/A4988).

   
                            +--------------------------+
                            |  Alimentation 12V / 24V  |
                            +--------------------------+
                                          |
                                          v
+-----------------------+     +--------------------------+     +--------------------------+
|  PC Hôte (Python)     | ==> |    MKS BASE V1.4         | ==> |  Moteurs Pas-à-Pas X/Y   |
|  G-code via USB Série |     |    (ATmega2560)          |     |  Cadre de broderie       |
+-----------------------+     +--------------------------+     +--------------------------+
                                     ^            |
                                     |            v
                     +-------------------+    +--------------------------+
                     | Capteur H21A1     |    | Variateur AC RobotDyn    |
                     | Synchro Aiguille  |    | Moteur 230V Couture      |
                     +-------------------+    +--------------------------+
   

---

## ⚙️ Caractéristiques Techniques Principales

* **Microcontrôleur :** ATmega2560 cadencé à $16\text{ MHz}$ (mémoire Flash $256\text{ ko}$, SRAM $8\text{ ko}$).
* **Pilotes Moteurs Intégrés :** Drivers A4982 configurables en $1/16$ de pas, avec dissipateurs thermiques intégrés.
* **Tension d'Alimentation :** $12\text{ V} - 24\text{ V DC}$ pour la section puissance moteurs.
* **Sorties MOSFET :** Présentes pour les sorties de chauffe (non utilisées pour la broderie, mais réassignables pour des actionneurs annexes).
* **Connecteurs Endstops :** 6 entrées fin de course protégées avec résistances de pull-up (utilisées pour les butées X/Y et les entrées capteurs).
* **Port Série USB :** Puce FTDI / CH340 pour la communication série avec le script Python streamer.

---

## 🎯 Rôle et Affectation des Ports dans le Projet

1. **Axes Pas-à-Pas X et Y :**
   * Connecteur moteur **X** : Translation gauche/droite du cadre.
   * Connecteur moteur **Y** : Translation avant/arrière du chariot.
2. **Synchronisation Aiguille (Capteurs Optiques TCST2300) :**
   * Deux fourches optiques **TCST2300** raccordées sur les entrées numériques **`D51`** et **`D53`** (avec résistances de tirage externes $33\text{ k}\Omega$, **sans pull-up interne**) pour détecter la fenêtre d'autorisation (aiguille hors du tissu).
3. **Fins de Course Plateau X et Y :**
   * Raccordés sur les entrées `X_min`, `X_max`, `Y_min`, `Y_max` (dont `D2 / PE4` et `D3 / PE5`) pour le homing (`M130`) et la sécurité de course.
4. **Pilotage du Moteur de Couture 230 V AC :**
   * **Mode Variateur AC (`controle_moteur_v2_1.ino`) :** Détection du passage à zéro secteur (H11AA1) sur **`PD3 / INT3 / D18`** (front descendant, pull-down externe $10\text{ k}\Omega$) et commande du MOC3021M sur **`PC6 / D31`** (active-low).
   * **Mode Relais (`controle_moteur_v2.ino`) :** Commande tout-ou-rien du relais sur **`PD2 / D19`** (`Z+`).

---

## 🚀 Prochaines Étapes
- [ ] Raccorder les connecteurs 4 broches des moteurs pas-à-pas X et Y.
- [ ] Alimenter la carte via une alimentation stabilisée $12\text{ V} / 5\text{ A}$.
- [ ] Connecter le câble USB et valider la communication série avec  src/python/communication/serial_bridge.py .

---
**Ressources & Schémas Associés :**
* [[MKS_BASE_PINS.pdf]] — Brochage officiel MKS Base
* [[MKS_BASE_V1_4_Schematic_Alimentation_P1.pdf]] — Schéma Alimentation
* [[MKS_BASE_V1_4_Schematic_MOSFETs_P2.pdf]] — Schéma Étage de puissance
* [[MKS_BASE_V1_4_Schematic_Drivers_P3.pdf]] — Schéma Drivers Moteurs A4982
* [[ATMEGA640.PDF]] — Datasheet Famille Microcontrôleur ATmega
* [[Cahier_des_Charges|Cahier des Charges Broderie]]
* [[Plateau_XY_et_Mecanique|Mécanique Plateau XY]]
* [[Protocole_Serie|Protocole Série PC ↔ MKS Base]]
