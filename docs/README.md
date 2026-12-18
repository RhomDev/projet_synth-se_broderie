# 📚 Documentation du Projet (`docs/`)

Ce répertoire constitue la base de connaissances complète du projet (utilisable directement comme coffre **Obsidian** via [`00_Tableau_de_Bord.md`](00_Tableau_de_Bord.md) et [`Projet_Broderie.canvas`](Projet_Broderie.canvas)).

## Organisation des dossiers

| Dossier | Contenu |
| :--- | :--- |
| **[`01_Gestion_Projet/`](01_Gestion_Projet/)** | Cahier des charges, suivi des tâches, répartition par personne, nomenclature (BOM), WBS et planning Gantt (`Planning_Gantt.gan`), tutoriel Janome Facility 21. |
| **[`02_Electronique_et_Puissance/`](02_Electronique_et_Puissance/)** | Carte mère `MKS Base V1.4`, variateur AC (`H11AA1` + `MOC3021M` + TRIAC / mode relais), dimensionnement moteur pas-à-pas `17HS4401`, étude Fast PWM, captures oscilloscope. |
| **[`03_Capteurs_et_Synchronisation/`](03_Capteurs_et_Synchronisation/)** | Capteurs optiques `TCST2300` (solution retenue sur `D51`/`D53`), notes de décision et fiches archivées (`H21A1`, comparateur AOP, encodeur `SEN0230`). |
| **[`04_Mecanique_et_Cinematique/`](04_Mecanique_et_Cinematique/)** | Cinématique du plateau XY, calculs de résolution ($12{,}5\ \mu\text{m}$), contraintes de synchronisation et pièces CAO (`hardware/meca/`). |
| **[`05_Logiciel_et_Firmware/`](05_Logiciel_et_Firmware/)** | Architecture logicielle globale, protocole série v1/v2 (`Protocole_Serie.md`), détail des firmwares Arduino (`Firmware_Arduino.md`), application PySide6 (`Application_Python_IHM.md`) et module G-code (`Module_Gcode.md`). |
| **[`assets/`](assets/)** | Photos machine, captures et schémas visuels. |
| **[`datasheets/`](datasheets/)** | Fiches techniques constructeurs (Janome, 17HS4401, H11AA1, MOC3020, BTA16, MKS Base V1.4, ATmega2560). |
| **[`templates/`](templates/)** | Modèles Obsidian (fiche technique, journal de bord, tâche). |
