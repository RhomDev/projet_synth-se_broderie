#include <Arduino.h>

// Définition des broches sur ESP32-WROOM-32
constexpr uint8_t PIN_ZERO_CROSS = 34; // Entrée H11A1 (Pin 4)
constexpr uint8_t PIN_TRIAC      = 16; // Sortie MOC3021 (Pin 1 via R5)

// Paramètres réseau secteur 50 Hz (1 demi-alternance = 10 ms = 10 000 µs)
constexpr uint32_t HALF_CYCLE_US    = 10000;
constexpr uint32_t PULSE_WIDTH_US   = 50;   // Durée de l'impulsion de gâchette (50 µs suffisent)
constexpr uint32_t MIN_DELAY_US     = 400;  // Marge de sécurité au début de l'alternance
constexpr uint32_t MAX_DELAY_US     = 9400; // Marge de sécurité avant le prochain zéro

// Variables partagées entre les interruptions et la boucle principale
volatile uint32_t firingDelayUs = 5000; // Retard d'amorçage (5000 µs = ~50% de puissance)
volatile bool     triacEnabled  = true; // Permet de couper complètement la charge

hw_timer_t *dimmerTimer = nullptr;
portMUX_TYPE timerMux   = portMUX_INITIALIZER_UNLOCKED;

// --- ISR 1 : Timer matériel (déclenche puis coupe l'impulsion TRIAC) ---
void IRAM_ATTR onDimmerTimer() {
  static bool pulseActive = false;

  if (!pulseActive) {
    // 1. Fin du retard de phase : on envoie l'impulsion vers le MOC3021
    digitalWrite(PIN_TRIAC, HIGH);
    pulseActive = true;

    // On reprogramme le timer pour couper l'impulsion dans 50 µs
    timerWrite(dimmerTimer, 0);
    timerAlarm(dimmerTimer, PULSE_WIDTH_US, false, 0);
  } else {
    // 2. Fin des 50 µs : on coupe la LED du MOC3021 (le TRIAC reste amorcé jusqu'au prochain 0V)
    digitalWrite(PIN_TRIAC, LOW);
    pulseActive = false;
    timerStop(dimmerTimer);
  }
}

// --- ISR 2 : Détection du passage par zéro (H11A1) ---
void IRAM_ATTR onZeroCross() {
  // Sécurité anti-rebond : on ignore les faux fronts trop proches (< 8 ms)
  static uint32_t lastZeroCrossUs = 0;
  uint32_t now = micros();
  if (now - lastZeroCrossUs < 8000) {
    return;
  }
  lastZeroCrossUs = now;

  // On s'assure que la sortie est bien à l'état bas
  digitalWrite(PIN_TRIAC, LOW);

  if (!triacEnabled) {
    timerStop(dimmerTimer);
    return;
  }

  // Lecture sécurisée du retard demandé
  portENTER_CRITICAL_ISR(&timerMux);
  uint32_t delayUs = firingDelayUs;
  portEXIT_CRITICAL_ISR(&timerMux);

  // Lancement du timer en coup unique (one-shot) pour déclencher après delayUs
  timerWrite(dimmerTimer, 0);
  timerAlarm(dimmerTimer, delayUs, false, 0);
  timerStart(dimmerTimer);
}

// --- Fonction utilitaire : régler la puissance de 0 à 100 % ---
void setPowerPercent(float percent) {
  if (percent <= 1.0f) {
    portENTER_CRITICAL(&timerMux);
    triacEnabled = false;
    portEXIT_CRITICAL(&timerMux);
    digitalWrite(PIN_TRIAC, LOW);
    return;
  }

  if (percent > 100.0f) percent = 100.0f;

  // 100 % puissance = retard minimal (MIN_DELAY_US)
  //   0 % puissance = retard maximal (MAX_DELAY_US)
  uint32_t newDelay = MAX_DELAY_US - (uint32_t)((percent / 100.0f) * (MAX_DELAY_US - MIN_DELAY_US));

  portENTER_CRITICAL(&timerMux);
  firingDelayUs = newDelay;
  triacEnabled  = true;
  portEXIT_CRITICAL(&timerMux);
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIAC, OUTPUT);
  digitalWrite(PIN_TRIAC, LOW);

  // R4 (10 kΩ) est déjà présente en pull-down externe sur ton schéma
  pinMode(PIN_ZERO_CROSS, INPUT);

  // Initialisation du timer matériel à 1 MHz (1 tick = 1 µs)
  dimmerTimer = timerBegin(1000000);
  timerAttachInterrupt(dimmerTimer, &onDimmerTimer);

  // Sur ton schéma, INT4 est à 3,3V durant l'alternance et chute à 0V au passage par zéro -> FALLING
  attachInterrupt(digitalPinToInterrupt(PIN_ZERO_CROSS), onZeroCross, FALLING);

  setPowerPercent(0); // Démarre charge coupée par sécurité
  Serial.println("Gradateur ESP32 pret. Entrez une valeur entre 0 et 100 (%) dans le moniteur serie :");
}

void loop() {
  // Exemple de pilotage via le moniteur série (envoie un nombre de 0 à 100)
  if (Serial.available() > 0) {
    float power = Serial.parseFloat();
    // Vide le reste du buffer (retour à la ligne)
    while (Serial.available() > 0) Serial.read();

    setPowerPercent(power);
    Serial.printf("Puissance reglee a : %.1f %% (retard : %u us)\n", power, firingDelayUs);
  }
}