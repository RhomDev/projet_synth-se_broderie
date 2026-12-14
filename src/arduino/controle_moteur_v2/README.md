# Firmware v2 de la brodeuse

Sketch Arduino pour la MKS Base V1.4 (ATmega2560). Protocole : `docs/05_Logiciel_et_Firmware/Protocole_Serie.md`.

**État : écrit et compilé, jamais téléversé ni testé sur la carte.**
Ajout du 09/12/2026 : relais du moteur de couture sur PD2 (D19), commande `M140`. Compilé, pas encore testé.

## Rapport au firmware v1

Le firmware v1 (`../controle_moteur_step/main_controle_motor/`) n'est pas modifié : c'est la version de retour arrière.

| Inchangé | Nouveau |
| :--- | :--- |
| Broches, micropas 1/16, drivers toujours actifs | Compteur de position par axe (micropas émis) |
| Timer 2 à 25 kHz, accumulateurs 16 bits | Mode manuel (`M112 S1`) : pas émis même fenêtre fermée |
| Fins de course : bloquent seulement le sens qui y mène | Rampes, déplacements comptés avec arrêt exact, prise d'origine |
| Fenêtre aiguille D53 / D51, voyants D31 / D33 | Chien de garde (`M113`), alarmes (`M114`) |
| `M100`, `M101`, `M102`, lignes `X…` / `Y…` | Ligne d'état `M111`, réponses `ok` / `err` |
| | Moteur de couture : relais sur PD2 (D19), `M140 S0/S1`, champ `ac` de `M111` |

Différences volontaires avec la v1 :
- une valeur `X…`/`Y…` au-delà de 32 768 est bornée à 32 768 (la v1 devenait erratique) ;
- les commandes sont exécutées à la fin de ligne (`\n`), plus à l'espace : `serial_bridge.py` envoie déjà `\n` ;
- un mot illisible dans une ligne `X…`/`Y…` est ignoré en entier.

## Relais du moteur de couture (à régler AVANT le premier téléversement)

La vitesse du moteur se règle à la main ; la carte ne fait que l'allumer et l'éteindre. Le moteur est câblé sur le contact **NO** du relais. La commande du relais est sur **PD2 = D19** (connecteur Z+ / Z_MAX de la MKS Base). Attention, PD2 n'est **pas** D2 : D2 = PE4 = fin de course X+.

Le sketch **ne compile pas** tant que `RELAIS_ACTIF_HAUT` n'est pas choisi (en tête du fichier) : un mauvais choix démarrerait le moteur à la mise sous tension.

**Réglage actuel : `RELAIS_ACTIF_HAUT 1`** (relais testé le 10/12/2026 : il colle quand l'entrée de commande est à +5 V). Avec un relais actif haut, l'étape 9 de l'essai (aucun collage pendant un redémarrage) est **obligatoire** avant de brancher le secteur.

**Trouver le niveau actif, machine à coudre débranchée du secteur :**

1. Fil de commande du relais débranché de D19, module relais alimenté normalement.
2. Relier l'entrée de commande à GND, puis à +5 V. Le niveau qui fait **coller** le relais (clic, voyant du module) est le niveau actif.
3. Colle à +5 V : `#define RELAIS_ACTIF_HAUT 1`. Colle à GND : `#define RELAIS_ACTIF_HAUT 0`.

**Le relais est coupé** au démarrage (niveau d'arrêt écrit avant de passer PD2 en sortie), par `M110`, par `M140 S0`, par le chien de garde (même axes à l'arrêt) et par toute alarme bloquante. `M140 S1` est refusé (`err M140 6`) tant qu'une alarme bloquante est active.

**Pendant un redémarrage** (ouverture du port série = signal DTR, bouton reset, téléversement), PD2 est une entrée pendant 1 à 2 s : le relais suit alors le câblage. Si le connecteur Z+ a une résistance de rappel au +5 V, un module **actif haut** risque de coller pendant ce temps. Vérifier à l'essai ci-dessous, secteur débranché.

## Points à relire en priorité

1. `ISR(TIMER2_COMPA_vect)` : condition d'émission d'un pas, comptage de position, arrêt exact sur la cible.
2. `gerer_axe()` : profil trapèze de `M122`/`M123` (freinage quand `reste ≤ v²/2a`), prise d'origine.
3. `ISR(PCINT0_vect)` : mesure de la fenêtre (`M100` inchangé, `va` sur 32 bits).
4. Le passage en mode broderie (`M112 S0`) arrête les mouvements v2 en cours (`M120` à `M130`).
5. Relais : `relais_arret()` en tête de `setup()`, `tache_1khz()` (chien de garde, alarme bloquante), `case 110`, `case 140`.

## Compiler et téléverser

Arduino IDE : carte « Arduino Mega or Mega 2560 », processeur ATmega2560. Ou en ligne de commande :

```bash
arduino-cli compile --fqbn arduino:avr:mega:cpu=atmega2560 src/arduino/controle_moteur_v2
arduino-cli upload  --fqbn arduino:avr:mega:cpu=atmega2560 -p /dev/ttyUSB0 src/arduino/controle_moteur_v2
```

Sans modifier le fichier, `arduino-cli` peut aussi recevoir la constante : `--build-property "compiler.cpp.extra_flags=-DRELAIS_ACTIF_HAUT=0"`.

Compilation vérifiée le 10/12/2026 (core arduino:avr 1.8.8), avec `RELAIS_ACTIF_HAUT 1` : 9 646 octets de flash, 689 octets de RAM, aucun avertissement dans le sketch.

## Premier essai (dans cet ordre)

Prévoir de couper l'alimentation 12 V à tout moment. Commencer à basse vitesse. **Machine à coudre débranchée du secteur** jusqu'à l'étape 10.

1. **Sans 12 V** (USB seul) : connecter l'application. Elle doit détecter la v2 (`M111` répond). Vérifier la ligne d'état.
2. **Fins de course** : appuyer à la main sur chacune ; le voyant correspondant doit s'allumer dans l'onglet capteurs.
3. **Fenêtre aiguille** : tourner le volant à la main ; « Fenêtre aiguille » doit s'ouvrir et se fermer, et `va` donner une durée.
4. **Avec 12 V**, mode manuel : jog lent en X+ puis X−. Vérifier le sens et que le compteur suit.
5. **Sens et fins de course** : en jog lent vers Xmax, appuyer à la main sur Xmax : l'axe doit s'arrêter, et l'alarme d'information « fin de course X » apparaître. Idem pour Xmin, Ymin, Ymax.
6. **Chien de garde** : lancer un jog lent, puis débrancher le câble USB. L'axe doit s'arrêter en moins de 0,5 s.
7. **Prise d'origine** à vitesse réduite, puis mesure des courses.
8. **Charge série** : pendant un déplacement rapide, vérifier que `al` reste à 0 (aucune erreur de réception).
9. **Relais, toujours sans secteur** :
   - à la connexion (redémarrage) et au bouton reset, le relais ne doit **pas** coller, même brièvement ;
   - bouton « Marche » de l'application : le relais colle, la tuile affiche « en marche » (`ac=1`) ;
   - « Arrêt moteur », puis ARRÊT (Échap) : le relais retombe à chaque fois ;
   - chien de garde : relais en marche, axes arrêtés, débrancher l'USB → le relais retombe en moins de 0,5 s.
10. Seulement ensuite : brancher le secteur et refaire « Marche » / « Arrêt moteur » avec la vitesse réglée au minimum.

## Retour à la v1

Téléverser `src/arduino/controle_moteur_step/main_controle_motor/`. L'application détecte alors le firmware v1 et passe en mode diagnostic (capteurs seulement). **La v1 ne commande pas PD2** : l'état du relais dépend alors du câblage ; débrancher le moteur du secteur.
