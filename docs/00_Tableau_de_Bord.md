---
titre: 🧵 Tableau de Bord — Projet Brodeuse Numérique CNC
date: 2026-12-16
projet: Module Broderie
tags:
  - dashboard
  - moc
  - projet_broderie
  - synthese
statut: actif
aliases:
  - Tableau de Bord
  - Accueil
  - Home
  - MOC
---

# 🧵 Tableau de Bord — Brodeuse Numérique CNC

> [!NOTE]
> **Projet de Synthèse :** Rétrofit et automatisation d'une machine à coudre conventionnelle (**Janome Facility 21**) en brodeuse numérique 2 axes ($X/Y$) pilotée par G-code, synchronisée sur la cinématique de l'aiguille.

---

## 🗺️ Navigation Rapide (Map of Content)

```
                              [ PROJET BRODERIE CNC ]
                                         |
     +---------------+---------------+---+---------------+---------------+
     |               |               |                   |               |
     v               v               v                   v               v
📋 Gestion &     ⚡ Électronique    👁️ Capteurs &       ⚙️ Mécanique &   💻 Logiciel &
   Feuille Route    & Puissance     Synchronisation      Cinématique     Firmware
```

### 📋 1. Gestion de Projet & Spécifications
* [[Cahier_des_Charges|🎯 Cahier des Charges & Objectifs]] — Spécifications issues du sujet initial, missions et jalons.
* [[Suivi_des_Taches|📋 Feuille de Route & Suivi des Tâches]] — Checklist active, avancement par phase et tâches restantes.
* [[Repartition_Taches_Par_Personne|👥 Répartition des Tâches par Personne]] — Attribution des rôles et sous-systèmes.
* [[BOM_Liste_des_Besoins|🛒 Nomenclature des Besoins (BOM)]] — Devis et liste des composants.
* [[Structure_Taches_Gantt|📊 Décomposition des Tâches WBS (Gantt)]] — Liste structurée des tâches avec dépendances.
* [[Planning_Gantt.gan|📅 Fichier GanttProject]] — Calendrier prévisionnel (soutenance le 28/01/2027).
* [[Tutoriel_Machine_a_Coudre|🧵 Tutoriel Janome Facility 21]] — Guide d'enfilage et de fonctionnement machine.

### ⚡ 2. Électronique & Puissance
* [[Carte_MKS_Base_V1_4|🧠 Carte MKS Base V1.4]] — Carte mère (ATmega2560), drivers A4982, brochage complet.
* [[Module_Variateur_AC|🔌 Module Variateur AC (TRIAC / H11AA1 / MOC3021M)]] — Découpe de phase pour régulation moteur 230 V et mode relais.
* [[Acceleration_Max_Moteur_17HS4401|📈 Accélération Max Moteur 17HS4401]] — Modèle dynamique, vitesse du coude et dimensionnement des profils.
* [[Configuration_PWM_Arduino|⏱️ Configuration Fast PWM (25 kHz)]] — Étude des registres Timer 1 sur ATmega2560.

### 👁️ 3. Capteurs & Synchronisation Aiguille
* [[Capteur_Optique_TCST2300|👁️ Capteurs Optiques TCST2300]] — Détection de fenêtre aiguille (D51 / D53) et calcul des résistances de tirage.
* [[Capteur_Fin_de_Course_Aiguille|🛑 Capteur Fin de Course Aiguille (PMH & Homing)]] — Étude du point mort haut.
* [[Note_Decision_Capteur_Fourche_H21A1|📌 Note de Décision : Abandon Fourche H21A1]] — Historique des choix capteurs.
* [[Fourche_Optique_H21A1|⚠️ Fourche Optique H21A1 (Archivée)]] — Étude initiale et raisons de son abandon.
* [[Conditionnement_AOP_H21A1|🛠️ Conditionnement AOP LM393 (Archivé)]] — Carte comparatrice (obsolète).
* [[comparateur-aop-choix|🔬 Choix de l'AOP Comparateur (Archivé)]] — Comparatif LM318/TL081 vs LM393.
* [[Encodeur_Rotatif_SEN0230|⚠️ Encodeur Rotatif SEN0230 (Abandonné)]] — Étude initiale abandonnée au profit du double capteur optique.

### ⚙️ 4. Mécanique & Cinématique
* [[Plateau_XY_et_Mecanique|📐 Plateau XY, Cinématique & Pièces CAO]] — Cadre de broderie, courroies GT2, résolution ($12{,}5\ \mu\text{m}$) et fichiers `.prt`.

### 💻 5. Logiciel & Firmware
* [[Architecture_Logicielle|💻 Architecture Logicielle & Pipeline Numérique]] — Vue d'ensemble du flux de données PC ↔ carte.
* [[Protocole_Serie|🔌 Protocole Série PC ↔ MKS Base]] — Spécification complète v1 et v2 (`M100`–`M141`, 1 000 000 bauds).
* [[Firmware_Arduino|⚙️ Firmware Arduino (ATmega2560 / MKS Base)]] — Timer 2 (25 kHz), tâche 1 kHz, variateur AC Timer 1 (`controle_moteur_v2_1`) et mode relais (`controle_moteur_v2`).
* [[Application_Python_IHM|🖥️ Application Hôte Python & IHM PySide6]] — Couches `communication/`, `machine/`, `ui/`, `algorithms/` et sécurité.
* [[Module_Gcode|📄 Module G-code (Analyse & Exécution)]] — Parseur `gcode.py`, exécuteur `GcodeRunner` et panneau `gcode_panel.py`.

### 📅 6. Journaux de Bord Quotidiens
* [[2026-12-16|📅 Journal du 15–16 Décembre 2026]] — Exports PCB, firmware v2.1, module G-code Python & mise à jour documentation.
* [[2026-12-14|📅 Journal du 14 Décembre 2026]] — PCB variateur AC, tests `H11AA1`/`MOC3021M` ATmega2560, panneau couture Python.
* [[2026-12-09|📅 Journal du 09 Décembre 2026]] — Schéma pédale machine, spécification relais `M140`.
* [[2026-12-03|📅 Journal du 03 Décembre 2026]] — Capture oscilloscope `H11AA1` et essais variateur.
* [[2026-11-26|📅 Journal du 26 Novembre 2026]] — Conception CAO du boîtier variateur AC.
* [[2026-11-19|📅 Journal du 19 Novembre 2026]] — Création `controle_moteur_v2_1.ino` et packaging PyInstaller.
* [[2026-11-12|📅 Journal du 12 Novembre 2026]] — Modèle moteur 17HS4401, `motion_model.py`, double capteur optique.
* [[2026-11-05|📅 Journal du 05 Novembre 2026]] — Passage au double capteur optique et abandon de l'encodeur.
* [[2026-11-02|📅 Journal du 02 Novembre 2026]] — Essais manuels et pivot capteurs.
* [[2026-10-23|📅 Journal du 23 Octobre 2026]] — Étude des AOP et dimensionnement.
* [[2026-10-01|📅 Journal du 01 Octobre 2026]] — Restructuration du dépôt & déploiement Obsidian.
* [[2026-09-30|📅 Journal du 30 Septembre 2026]] — Conception PCB & étude variateur AC.
* [[2026-09-29|📅 Journal du 29 Septembre 2026]] — Étude initiale MKS Base et capteur.

---

## 🧩 Architecture Système Visuelle

```mermaid
flowchart TD
    subgraph PC["🖥️ Ordinateur Hôte (Python / PySide6)"]
        Gcode["Fichier G-code<br>(.gcode / .nc / .txt)"] --> Runner["GcodeRunner & MotionController<br>`src/python/machine/`"]
        Runner --> Link["Liaison Série (1 000 000 bauds)<br>`communication/link.py`"]
    end

    subgraph MKS["🧠 Carte MKS Base V1.4 (ATmega2560)"]
        USB["UART0 USB<br>Protocole v1 / v2"] --> Parser["Interpréteur & Tâche 1 kHz<br>`controle_moteur_v2_1.ino`"]
        Parser --> ControlStep["Génération Pas (Timer 2, 25 kHz)<br>Drivers A4982 (X / Y)"]
        Parser --> ControlAC["Découpe de Phase (Timer 1)<br>Sortie MOC3021M (PC6 / D31)"]
        ZeroCross["Détection Zéro Secteur (H11AA1)<br>PD3 / INT3 / D18"] --> ControlAC
        OptoAig["Capteurs Optiques TCST2300<br>D51 / D53 (Fenêtre Aiguille)"] --> Parser
        EndstopsXY["Fins de Course X / Y<br>(X_min, X_max, Y_min, Y_max)"] --> Parser
    end

    subgraph Hardware["⚙️ Machine & Actionneurs"]
        ControlStep --> MotXY["Moteurs NEMA 17 (17HS4401)<br>Axes X & Y Plateau GT2"]
        ControlAC --> Dimmer["Carte Variateur AC<br>(H11AA1 + MOC3021M + TRIAC)"]
        Dimmer --> MotCouture["Moteur 230V AC<br>Janome Facility 21"]
        MotCouture --> Mecanisme["Cinématique Aiguille<br>& Canette"]
        Mecanisme --> OptoAig
        MotXY --> EndstopsXY
    end

    Link <== USB ==> USB
```

---

## 🚀 Vue Interactive Canvas
> [!TIP]
> Ouvrez la vue visuelle interactive complète : **[[Projet_Broderie.canvas]]** pour explorer les blocs d'interconnexion matérielle et logicielle sous forme de schéma dynamique.

---

## 📚 Bibliothèque de Datasheets & Schémas PDF
* 📄 `docs/datasheets/fiche technique - janome facility 21.pdf`
* 📄 `docs/datasheets/moteur_step/17HS4401.pdf`
* 📄 `docs/datasheets/H11AA1.PDF` / `PC814.PDF` / `BTA16B.PDF`
* 📄 `docs/datasheets/carte_arduino/` (Schémas MKS Base V1.4, brochage, ATmega2560)
* 📄 `docs/datasheets/variateurAC/` (Documentation variateur AC)

---

## ⚙️ Outils & Modèles Obsidian
Pour créer une nouvelle note propre et standardisée, utilisez les modèles dans `docs/templates/` :
* [[Template_Fiche_Technique.md]] (pour un composant électronique ou mécanique)
* [[Template_Journal.md]] (pour le rapport quotidien de séance)
* [[Template_Tache.md]] (pour une nouvelle tâche ou réunion)
