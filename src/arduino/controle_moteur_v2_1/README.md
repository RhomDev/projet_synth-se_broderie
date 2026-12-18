# Firmware v2.1 — Brodeuse + Variateur AC (`controle_moteur_v2_1`)

Firmware complet pour la carte **MKS Base V1.4 (ATmega2560 à 16 MHz)**. Il reprend l'intégralité du firmware v2 (génération de pas Timer 2 à 25 kHz, rampes et profils 1 kHz, prise d'origine `M130`, chien de garde `M113`, protocole v1/v2 à 1 000 000 bauds) et intègre le pilotage du **variateur AC à découpe de phase** pour le moteur de couture 230 V.

## Architecture matérielle et brochage

| Fonction | Broche ATmega2560 | Broche Arduino / MKS | Remarques |
| :--- | :--- | :--- | :--- |
| **Pas / Dir X** | `PF0` / `PF1` | `D54` / `D55` | Driver A4982 axe X (1/16 micropas) |
| **Pas / Dir Y** | `PF6` / `PF7` | `D60` / `D61` | Driver A4982 axe Y (1/16 micropas) |
| **Capteurs aiguille (TCST2300)** | `PB2` / `PB0` | `D51` / `D53` | Entrées **sans pull-up interne** (pull-up externe $33\text{ k}\Omega$) |
| **Voyant fenêtre aiguille** | `PC4` | `D33` | LED témoin (`PC6` réaffecté au TRIAC) |
| **Passage à zéro secteur (H11AA1)** | `PD3` (`INT3`) | `D18` | Front descendant, pull-down externe $10\text{ k}\Omega$ |
| **Gâchette opto-triac (MOC3021M)** | `PC6` | `D31` | **Active-low** (`0 V` = LED allumée, `5 V` = LED éteinte) |

## Fonctionnement du variateur AC (Timer 1)

* **Timer 1 (mode CTC, prescaler 8 → $0{,}5\ \mu\text{s}/\text{tick}$)** : dédié exclusivement au retard d'amorçage du TRIAC (Timer 2 reste réservé aux moteurs pas-à-pas).
* **Plage de retard** : de $400\ \mu\text{s}$ ($\approx 100\,\%$) à $9\,400\ \mu\text{s}$ ($\approx 0\,\%$), avec une impulsion de gâchette de $50\ \mu\text{s}$.
* **Rampe & sécurité** :
  * Rampe logicielle de $\pm 1\,\%$ toutes les $20\text{ ms}$ ($50\,\%/\text{s}$) à la montée/descente, coupure immédiate sur `M140 S0`.
  * Refus avec `err M140 8` si aucun passage à zéro secteur n'est détecté sur `PD3`.
  * Perte du secteur en marche : coupure du TRIAC et positionnement du bit d'alarme `0x10` (`AL_MOTEUR`) dans `M111`.
  * `M110`, le chien de garde (`M113`) et les alarmes bloquantes coupent immédiatement le moteur.
* **Télémétrie (`M141`)** : renvoie `ok M141 sc=<consigne> sv=<rampe> sec=<0/1> f10=<Hz*10> dl=<delai_us> w=0`.

## Compiler et téléverser

```bash
arduino-cli compile --fqbn arduino:avr:mega:cpu=atmega2560 src/arduino/controle_moteur_v2_1
arduino-cli upload  --fqbn arduino:avr:mega:cpu=atmega2560 -p /dev/ttyUSB0 src/arduino/controle_moteur_v2_1
```
