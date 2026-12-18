# 🧵 Projet de Synthèse — Brodeuse Numérique CNC

Transformation et rétrofit d'une machine à coudre mécanique (**Janome Facility 21**) en **brodeuse numérique à commande numérique (CNC)** 2 axes ($X/Y$), synchronisée électroniquement sur la cinématique de l'aiguille.

---

## 🎯 Vue d'Ensemble

Ce projet multidisciplinaire associe mécanique, électronique de puissance, microcontrôleur temps réel et pilotage logiciel :

* **Mécanique :** Plateau 2 axes ($X/Y$) guidé sur rails linéaires et entraîné par courroies crantées GT2 (poulie 20 dents, résolution $12{,}5\ \mu\text{m}$ en $1/16$ de pas) supportant le cadre de broderie textile.
* **Électronique de Commande :** Carte mère **MKS Base V1.4** (microcontrôleur ATmega2560 cadencé à $16\text{ MHz}$ + drivers pas-à-pas A4982 intégrés), liaison série USB à **1 000 000 bauds**.
* **Synchronisation Aiguille :** Détection de la fenêtre d'autorisation (aiguille hors du tissu) par **deux fourches optiques TCST2300** raccordées sur les entrées `D51` et `D53` (avec résistances de tirage externes $33\text{ k}\Omega$, sans pull-up interne).
* **Moteur de Couture ($230\text{ V AC}$) :** Deux firmwares v2 coexistent selon le montage utilisé :
  * **Variateur AC à découpe de phase (`src/arduino/controle_moteur_v2_1/`) :** Carte dédiée à base de **H11AA1** (détection passage à zéro sur `PD3 / INT3 / D18`) et **MOC3021M + TRIAC** (gâchette active-low sur `PC6 / D31`), commandes `M140 S0..100` et `M141`. PCB conception KiCad dans `hardware/elect/carte_variation_AC/` et boîtier 3D dans `hardware/meca/Assemblage_boitier_variateur.prt`.
  * **Relais tout-ou-rien (`src/arduino/controle_moteur_v2/`) :** Commande marche/arrêt par relais sur `PD2 / D19` (`M140 S0` / `M140 S1`), vitesse réglée manuellement sur la machine.
* **Application Hôte Python (`src/python/`) :** Interface graphique **PySide6** (`main.py`) avec simulateur intégré (`--simulation`), pilotage manuel, ligne de test, contrôle du moteur de couture, visualisation du plateau et lecteur/exécuteur de fichiers **G-code** (`.gcode`, `.nc`, `.txt`).

---

## 📂 Architecture du Projet

```
projet_synth-se_broderie/
├── docs/                                # 📚 Base de connaissances & Coffre Obsidian
│   ├── 00_Tableau_de_Bord.md            # Hub central et carte de navigation (MOC)
│   ├── Projet_Broderie.canvas           # Schéma visuel interactif sous Obsidian
│   ├── 01_Gestion_Projet/               # Cahier des charges, suivi des tâches, BOM, Gantt
│   ├── 02_Electronique_et_Puissance/    # MKS Base V1.4, Variateur AC, TCST2300, calculs moteurs
│   ├── 03_Capteurs_et_Synchronisation/  # Fiches capteurs (TCST2300, fin de course, archives H21A1)
│   ├── 04_Mecanique_et_Cinematique/     # Cinématique plateau XY et calculs de pas
│   ├── 05_Logiciel_et_Firmware/         # Architecture logicielle et Protocole_Serie.md
│   ├── assets/                          # Images, schémas de principe et captures
│   ├── datasheets/                      # Fiches constructeurs et schémas PDF
│   └── templates/                       # Modèles Obsidian (Fiche technique, Journal, Tâche)
│
├── hardware/                            # 🛠️ Conception Matérielle (CAO / EDA)
│   ├── elect/                           # Schémas et PCB KiCad + PDFs de fabrication
│   │   ├── carte_variation_AC/          # PCB variateur AC (H11AA1 + MOC3021M + BTA16)
│   │   ├── carte_acquisition_capteur/   # PCB conditionnement AOP (archivé)
│   │   └── PCB_PCB1_2026-12-15_V1.0.pdf # Typons / exports de fabrication
│   └── meca/                            # Pièces CAO Creo (.prt) : plateau, supports, boîtier variateur
│
├── src/                                 # 💻 Code Source Exécutable
│   ├── arduino/                         # Firmwares ATmega2560 (C / C++)
│   │   ├── controle_moteur_v2_1/        # Firmware v2 + variateur AC (H11AA1 / MOC3021M)
│   │   ├── controle_moteur_v2/          # Firmware v2 + relais moteur (PD2 / D19)
│   │   ├── controle_moteur_step/        # Firmware v1 de référence
│   │   └── ...                          # Sketches de tests unitaires (H11AA1, H21A1, stepper)
│   └── python/                          # Application hôte PySide6
│       ├── main.py                      # Point d'entrée (--simulation pour le mode simulé)
│       ├── communication/               # Protocole v1/v2, liaison série, simulateur
│       ├── machine/                     # État, sécurité, mouvements, G-code, ligne de test
│       ├── ui/                          # Panneaux PySide6 (plateau, jog, G-code, couture, capteurs)
│       ├── algorithms/                  # Modèle cinématique (motion_model.py)
│       ├── tests/                       # Suite de tests unittest
│       └── requirements.txt             # Dépendances Python (PySide6, pyserial)
│
├── data/                                # 📊 Données d'Exécution & Mesures
│   ├── gcode/                           # Motifs de broderie et fichiers G-code
│   └── mesures/                         # Relevés d'essais et logs
│
└── reports/                             # 📝 Rapports & Livrables Académiques
    ├── journal/                         # Journaux de bord quotidiens datés
    ├── presentation/                    # Diaporamas et supports de soutenance
    └── rapport.tex                      # Rapport académique (LaTeX)
```

---

## 🚀 Démarrage Rapide (Application Python)

```bash
cd src/python
pip install -r requirements.txt

# Lancer l'interface avec le simulateur intégré (sans carte branchée)
python main.py --simulation

# Lancer les tests unitaires
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t .
```

---

## 🔮 Utilisation avec Obsidian

Le répertoire racine est configuré comme coffre (**Obsidian Vault**) prêt à l'emploi :
1. **Ouvrir le dossier :** Ouvrez le dossier `projet_synth-se_broderie` dans Obsidian.
2. **Tableau de Bord :** La note `docs/00_Tableau_de_Bord.md` sert de point d'entrée vers chaque composant du projet.
3. **Canvas Visuel :** Explorez `docs/Projet_Broderie.canvas` pour visualiser les liens entre modules logiciels et cartes électroniques.

---

## 👥 Intervenants
* **Romaric Pradeau** (RhomDev)
* **Maé Tazzioli** (matazzo)
