#include <avr/io.h>
#include <avr/interrupt.h>
#include <util/atomic.h>
#include <stdlib.h>

// Horloge 16 MHz avec Prescaler = 8 -> 1 tick = 0,5 µs (2 ticks = 1 µs)
#define F_CPU             16000000UL
#define TICKS_PER_US      2U
#define PULSE_WIDTH_TICKS (50U * TICKS_PER_US)    // Impulsion gâchette de 50 µs
#define MIN_DELAY_TICKS   (400U * TICKS_PER_US)   // Retard minimal (400 µs -> ~100%)
#define MAX_DELAY_TICKS   (9400U * TICKS_PER_US)  // Retard maximal (9400 µs -> ~0%)

// Macros pour la commande en GND piloté (Active-Low sur PC6)
#define MOC_ON()          (PORTC &= ~(1 << PC6))  // PC6 = 0V (GND) -> LED allumée
#define MOC_OFF()         (PORTC |=  (1 << PC6))  // PC6 = 5V       -> LED éteinte

volatile uint16_t firingDelayTicks = 10000; // 5000 µs par défaut
volatile uint8_t  triacEnabled     = 0;     // 0 = charge coupée, 1 = active
volatile uint8_t  pulseState       = 0;     // 0 = attente délai, 1 = impulsion en cours

// --- UART0 : Initialisation à 115 200 bauds (8N1, double vitesse U2X0) ---
void uart0_init(void) {
    // Pour 16 MHz et 115200 bauds avec U2X0 = 1 : UBRR0 = (16000000 / (8 * 115200)) - 1 = 16
    UCSR0A = (1 << U2X0);
    UBRR0H = 0;
    UBRR0L = 16;

    UCSR0B = (1 << RXEN0) | (1 << TXEN0);                  // Active réception et émission
    UCSR0C = (1 << UCSZ01) | (1 << UCSZ00);                // Format 8 bits, sans parité, 1 stop
}

void uart0_putc(char c) {
    while (!(UCSR0A & (1 << UDRE0)));
    UDR0 = c;
}

void uart0_puts(const char *str) {
    while (*str) {
        uart0_putc(*str++);
    }
}

void uart0_print_u8(uint8_t val) {
    char buf[4];
    utoa(val, buf, 10);
    uart0_puts(buf);
}

// --- ISR 1 : Interruption externe INT3 (PD3 - Détection passage par zéro) ---
ISR(INT3_vect) {
    MOC_OFF();
    pulseState = 0;

    if (!triacEnabled) {
        TCCR1B &= ~((1 << CS12) | (1 << CS11) | (1 << CS10));
        return;
    }

    TCNT1 = 0;
    OCR1A = firingDelayTicks;

    TIFR1  |= (1 << OCF1A);
    TIMSK1 |= (1 << OCIE1A);

    TCCR1B = (1 << WGM12) | (1 << CS11); // Démarre Timer1 (Prescaler = 8)
}

// --- ISR 2 : Comparaison Timer1 (Déclenchement puis coupure impulsion sur PC6) ---
ISR(TIMER1_COMPA_vect) {
    if (pulseState == 0) {
        MOC_ON(); // Tire PC6 à GND
        pulseState = 1;

        TCNT1 = 0;
        OCR1A = PULSE_WIDTH_TICKS;
    } else {
        MOC_OFF(); // Relâche PC6 à 5V
        pulseState = 0;

        TCCR1B &= ~((1 << CS12) | (1 << CS11) | (1 << CS10));
        TIMSK1 &= ~(1 << OCIE1A);
    }
}

// --- Initialisation matérielle du gradateur ---
void dimmer_init(void) {
    cli();

    // PC6 à HIGH avant passage en sortie (évite tout déclenchement au démarrage)
    MOC_OFF();
    DDRC |= (1 << DDC6);

    // PD3 (INT3) en entrée sans pull-up interne (pull-down externe R4 = 10 kΩ)
    DDRD  &= ~(1 << DDD3);
    PORTD &= ~(1 << PORTD3);

    // INT3 sur front descendant (FALLING)
    EICRA = (EICRA & ~(1 << ISC30)) | (1 << ISC31);
    EIFR  |= (1 << INTF3);
    EIMSK |= (1 << INT3);

    // Timer1 en mode CTC
    TCCR1A = 0;
    TCCR1B = (1 << WGM12);
    TCNT1  = 0;

    sei();
}

// --- Réglage de la puissance de 0 à 100 % ---
void dimmer_set_power(uint8_t percent) {
    if (percent == 0) {
        ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
            triacEnabled = 0;
        }
        MOC_OFF();
        return;
    }

    if (percent > 100) {
        percent = 100;
    }

    uint32_t span = (uint32_t)(MAX_DELAY_TICKS - MIN_DELAY_TICKS);
    uint16_t newDelay = MAX_DELAY_TICKS - (uint16_t)((span * percent) / 100U);

    ATOMIC_BLOCK(ATOMIC_RESTORESTATE) {
        firingDelayTicks = newDelay;
        triacEnabled     = 1;
    }
}

int main(void) {
    uart0_init();
    dimmer_init();
    dimmer_set_power(0); // Sécurité : démarre éteint (0 %)

    uart0_puts("Gradateur ATmega2560 pret.\r\n");
    uart0_puts("Envoyez une consigne entre 0 et 100 (%) suivie de Entree :\r\n");

    char rxBuf[8];
    uint8_t rxIdx = 0;

    while (1) {
        // Lecture non bloquante d'un caractère sur UART0
        if (UCSR0A & (1 << RXC0)) {
            char c = UDR0;

            if (c == '\r' || c == '\n') {
                if (rxIdx > 0) {
                    rxBuf[rxIdx] = '\0';
                    int val = atoi(rxBuf);
                    if (val < 0) val = 0;
                    if (val > 100) val = 100;

                    dimmer_set_power((uint8_t)val);

                    uart0_puts("Puissance : ");
                    uart0_print_u8((uint8_t)val);
                    uart0_puts(" %\r\n");

                    rxIdx = 0;
                }
            } else if (c >= '0' && c <= '9') {
                if (rxIdx < sizeof(rxBuf) - 1) {
                    rxBuf[rxIdx++] = c;
                }
            }
        }
    }
}