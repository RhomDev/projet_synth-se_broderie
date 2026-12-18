# Firmwares et Sketches Arduino (`src/arduino/`)

Ce répertoire regroupe les firmwares de production pour la carte **MKS Base V1.4 (ATmega2560)** ainsi que les sketches de test unitaire développés au cours du projet.

## Firmwares principaux (Brodeuse)

| Dossier | Version | Moteur de couture | État / Rôle |
| :--- | :--- | :--- | :--- |
| [`controle_moteur_v2_1/`](controle_moteur_v2_1/README.md) | **v2.1** | Variateur AC à découpe de phase (`H11AA1` sur `PD3/D18` + `MOC3021M` active-low sur `PC6/D31`, `M140 S0..100` & `M141`) | Firmware v2 complet avec pilotage continu du moteur 230 V AC |
| [`controle_moteur_v2/`](controle_moteur_v2/README.md) | **v2** | Relais tout-ou-rien sur `PD2/D19` (`M140 S0`/`S1`) | Firmware v2 sans variateur (vitesse réglée à la main) |
| `controle_moteur_step/` | **v1** | Non géré | Firmware v1 historique (`X`/`Y`, `M100`–`M102`), conservé comme version de repli |

La spécification complète du protocole série est dans [`docs/05_Logiciel_et_Firmware/Protocole_Serie.md`](../../docs/05_Logiciel_et_Firmware/Protocole_Serie.md).

## Sketches de test et prototypes

* **`test_moc_h11A1_Atmega/`** : Test en registres AVR purs sur ATmega2560 du variateur AC (détection passage à zéro `H11AA1` sur `PD3/INT3`, Timer 1 en mode CTC `0,5 µs/tick`, commande active-low du `MOC3021M` sur `PC6`, dialogue série à 115 200 bauds).
* **`test_moc_h11A1/`** : Prototype équivalent sur ESP32-WROOM-32 (`PIN_ZERO_CROSS = 34`, `PIN_TRIAC = 16`).
* **`pilotage_variateur/`** : Premiers essais du module variateur RobotDyn (`D2`/`D3`) et variantes de tests.
* **`detection_aiguille/`** & **`test_H21A1/`** : Premiers tests de détection aiguille (fourche `H21A1` sur interruption `INT2`, archivé).
* **`pilotage_stepper/`** & **`sketch_controle_moteur_step/`** : Essais unitaires de déplacement des moteurs pas-à-pas X et Y.

## Compilation rapide (`arduino-cli`)

```bash
# Exemple pour le firmware v2.1 (variateur AC)
arduino-cli compile --fqbn arduino:avr:mega:cpu=atmega2560 src/arduino/controle_moteur_v2_1
arduino-cli upload  --fqbn arduino:avr:mega:cpu=atmega2560 -p /dev/ttyUSB0 src/arduino/controle_moteur_v2_1
```
