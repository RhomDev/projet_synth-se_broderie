// Variateur AC (controle de phase) pilote par la console serie
// Cablage LED du MOC3021 (commande a l'etat BAS) :
//   +5 V --[200 ohm]-- pin 1 (MOC)      pin 2 (MOC) -- Arduino pin 3 (PE5)
// LED allumee = broche 3 a LOW, LED eteinte = broche 3 a HIGH.

// ---------- Réglages ----------
const uint16_t PULSE_TICKS = 125;    // 400 x 4 us = 1,6 ms (essais 20 Vcc) ; remettre 75 (300 us) sur secteur
const uint16_t TICKS_MIN   = 20;     // 80 us
const uint16_t TICKS_MAX   = 2300;   // 8 ms (essais 20 Vcc) ; remettre 2300 (9,2 ms) sur secteur
float   vin_rms = 230.0;              // 20 Vcc -> 7,07 V rms (commande "vin")
int32_t off_us  = 0;                 // commande "off" : >0 si le front ZC arrive AVANT le zéro réel

#define LED_ON()   (PORTE &= ~(1 << PE5))   // broche à LOW  = LED allumée
#define LED_OFF()  (PORTE |=  (1 << PE5))   // broche à HIGH = LED éteinte

// ---------- État ----------
volatile uint16_t delay_ticks = TICKS_MAX;
volatile bool     moteur_actif = false;
volatile bool     force_led = false;       // test : LED forcée allumée (commande "led")
volatile uint32_t zc_t_up = 0, zc_periode = 0, zc_larg = 0;
bool     mon = false;
uint32_t t_mon = 0;

// ---------- Journal d'événements ----------
enum { EV_ZC_UP, EV_ZC_DOWN, EV_TRIAC_ON, EV_TRIAC_OFF };
const char* const EV_NOM[] = {"ZC monte", "ZC descend", "TRIAC amorce", "TRIAC fin impulsion"};
const uint8_t NEV = 24;
volatile uint32_t ev_t[NEV];
volatile uint8_t  ev_k[NEV];
volatile uint8_t  ev_n = 0;
volatile bool     ev_run = false;

inline void logEv(uint8_t k) {
  if (ev_run && ev_n < NEV) { ev_t[ev_n] = micros(); ev_k[ev_n] = k; ev_n++; }
}

// ---------- Utilitaires ----------
uint32_t lire32(volatile uint32_t &v) {
  uint8_t s = SREG; cli(); uint32_t x = v; SREG = s; return x;
}

uint32_t halfUs() {                  // demi-période mesurée (10 ms si signal 100 Hz)
  uint32_t p = lire32(zc_periode);
  return (p > 8000 && p < 12000) ? p : 10000;
}

void arreter() {                     // sortie coupée, LED éteinte
  moteur_actif = false;
  force_led = false;
  LED_OFF();
}

void appliquerDelai(int32_t us) {    // délai après le front ZC, en microsecondes
  int32_t t = (us + off_us) / 4;
  if (t < TICKS_MIN) t = TICKS_MIN;
  if (t > TICKS_MAX) t = TICKS_MAX;
  if (force_led) { force_led = false; LED_OFF(); }
  uint8_t s = SREG; cli();
  delay_ticks = (uint16_t)t;
  SREG = s;
  moteur_actif = true;
}

void setPower(int p) {               // 0..100 %, linéaire en délai
  if (p <= 0) { arreter(); return; }
  if (p > 100) p = 100;
  appliquerDelai((100L - p) * 100L);
}

void setVoltage(float v) {           // tension de sortie rms (charge résistive)
  if (v <= 0) { arreter(); return; }
  float r = v / vin_rms;
  if (r > 1) r = 1;
  float lo = 0, hi = PI;             // Vout/Vin = sqrt(1 - a/PI + sin(2a)/(2PI)), décroissant
  for (uint8_t i = 0; i < 30; i++) {
    float a = (lo + hi) / 2;
    float f = sqrt(1 - a / PI + sin(2 * a) / (2 * PI));
    if (f > r) lo = a; else hi = a;
  }
  float alpha = (lo + hi) / 2;
  appliquerDelai((int32_t)(alpha / PI * halfUs()));
}

float voutEstimee() {
  if (!moteur_actif) return 0;
  uint8_t s = SREG; cli(); uint16_t tk = delay_ticks; SREG = s;
  float us = tk * 4.0f - off_us;
  if (us < 0) us = 0;
  float a = us / halfUs() * PI;
  if (a > PI) a = PI;
  return vin_rms * sqrt(1 - a / PI + sin(2 * a) / (2 * PI));
}

void status() {
  uint32_t per  = lire32(zc_periode);
  uint32_t larg = lire32(zc_larg);
  uint32_t age  = micros() - lire32(zc_t_up);
  Serial.print("ZC: ");
  if (age > 200000UL) {
    Serial.print("AUCUN SIGNAL");
  } else {
    Serial.print(per ? 1e6f / per : 0, 1);
    Serial.print(" Hz (periode "); Serial.print(per);
    Serial.print(" us), etat haut "); Serial.print(larg); Serial.print(" us");
    if (per > 15000) Serial.print(" [!1 seul front par periode secteur]");
  }
  Serial.print(" | niveau "); Serial.print((PINE & (1 << PE4)) ? 1 : 0);
  Serial.print(" | ");
  if (force_led) {
    Serial.print("LED forcee ON");
  } else if (moteur_actif) {
    uint8_t s = SREG; cli(); uint16_t tk = delay_ticks; SREG = s;
    Serial.print("delai "); Serial.print(tk * 4UL);
    Serial.print(" us, Vout~"); Serial.print(voutEstimee(), 2); Serial.print(" V rms");
  } else {
    Serial.print("sortie OFF");
  }
  Serial.println();
}

void dump() {                        // capture 50 ms d'événements
  ev_n = 0; ev_run = true; delay(50); ev_run = false;
  uint8_t n = ev_n;
  if (!n) { Serial.println("Aucun evenement (pas de signal ZC ?)"); return; }
  uint32_t t0 = ev_t[0];
  for (uint8_t i = 0; i < n; i++) {
    Serial.print("+"); Serial.print(ev_t[i] - t0); Serial.print(" us\t");
    Serial.println(EV_NOM[ev_k[i]]);
  }
}

void aide() {
  Serial.println(F("Commandes :"));
  Serial.println(F("  <0-100> ou p <0-100>  puissance en %"));
  Serial.println(F("  v <volts>             tension de sortie rms (charge resistive)"));
  Serial.println(F("  vin <volts>           tension rms d'entree (defaut 7.07)"));
  Serial.println(F("  off <us>              compensation du front ZC (>0 = front avant le zero)"));
  Serial.println(F("  stop | 0              sortie OFF"));
  Serial.println(F("  led 1 | led 0         test : force la LED du MOC allumee / eteinte"));
  Serial.println(F("  s                     etat       mon  etat auto toutes les 0,5 s"));
  Serial.println(F("  d                     journal des evenements (50 ms)"));
}

void traiter(String l) {
  l.trim(); l.toLowerCase();
  if (!l.length()) return;
  int sp = l.indexOf(' ');
  String cmd = (sp < 0) ? l : l.substring(0, sp);
  String arg = (sp < 0) ? "" : l.substring(sp + 1);
  float x = arg.toFloat();

  if (cmd == "p")                          setPower((int)x);
  else if (cmd == "v")                     setVoltage(x);
  else if (cmd == "vin") { if (x > 0) vin_rms = x; }
  else if (cmd == "off")                   off_us = (int32_t)x;
  else if (cmd == "stop")                  arreter();
  else if (cmd == "led") {
    moteur_actif = false;
    force_led = (x > 0);
    if (force_led) LED_ON(); else LED_OFF();
  }
  else if (cmd == "mon") { mon = !mon; t_mon = millis(); return; }
  else if (cmd == "d")   { dump(); return; }
  else if (cmd == "s")                     { }
  else if (cmd == "?" || cmd == "h")     { aide(); return; }
  else if (isDigit(cmd[0]))                setPower(cmd.toInt());
  else { Serial.println("Commande inconnue (? pour l'aide)"); return; }
  status();
}

// ---------- Setup / loop ----------
void setup() {
  Serial.begin(115200);
  Serial.setTimeout(50);
  cli();
  LED_OFF(); DDRE |= (1 << PE5);                 // sortie LED du MOC : repos = HIGH (LED éteinte)
  DDRE &= ~(1 << PE4);  PORTE |=  (1 << PE4);    // entrée ZC + pull-up
  EICRB &= ~(1 << ISC41); EICRB |= (1 << ISC40); // INT4 sur tout changement
  EIFR |= (1 << INTF4);
  EIMSK |= (1 << INT4);
  TCCR5A = 0; TCCR5B = 0; TIMSK5 = 0;
  sei();
  setPower(0);
  aide();
}

void loop() {
  if (Serial.available()) traiter(Serial.readStringUntil('\n'));
  if (mon && millis() - t_mon >= 500) { t_mon = millis(); status(); }
}

// ---------- ISR ----------
ISR(INT4_vect) {
  uint32_t now = micros();
  if (PINE & (1 << PE4)) {                       // front montant
    if (now - zc_t_up < 5000UL) return;          // anti-rebond
    zc_periode = now - zc_t_up;
    zc_t_up = now;
    logEv(EV_ZC_UP);
    if (!moteur_actif) { if (!force_led) LED_OFF(); return; }
    TCNT5 = 0;
    OCR5A = delay_ticks;
    OCR5B = delay_ticks + PULSE_TICKS;
    TIFR5  = (1 << OCF5A) | (1 << OCF5B);
    TIMSK5 = (1 << OCIE5A) | (1 << OCIE5B);
    TCCR5B = (1 << CS51) | (1 << CS50);          // prescaler 64
  } else {                                       // front descendant
    zc_larg = now - zc_t_up;
    logEv(EV_ZC_DOWN);
  }
}

ISR(TIMER5_COMPA_vect) {                         // délai écoulé : LED allumée
  if (moteur_actif) { LED_ON(); logEv(EV_TRIAC_ON); }
}

ISR(TIMER5_COMPB_vect) {                         // fin de l'impulsion : LED éteinte
  LED_OFF();
  TCCR5B = 0; TIMSK5 = 0;
  logEv(EV_TRIAC_OFF);
}