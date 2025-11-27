#include <stdio.h>
#include <math.h>
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "hardware/uart.h"
#include <string.h>
#include <stdlib.h>
#include <stdio.h>


#define LIGHT_SENSOR_PIN 26  // GPIO26 (ADC0)
#define UM_SENSOR_PIN 27     // GPIO27 (ADC1)
#define DHT_PIN 15            // GPIO15 para DHT11
#define TIMEOUT_US 1000  // timeout em micros para evitar bloqueio
#define VENTILADOR 6
#define BOMBA 7
#define UART_ID uart0
#define BAUD_RATE 9600
#define UART_TX_PIN 0
#define UART_RX_PIN 1

int temp_setpoint = 25;      // °C (pode ajustar pelo PC)
double soil_setpoint = 0.3;    // valor para solo seco


void send_telemetry(int temperature, int humidity,
                    uint16_t luz_adc, const char *luz_status,
                    double solo_percent,
                    int fan_state, int pump_state) {
    char buf[120];

    // DATA,temp,hum,luz_adc,luz_status,solo%,temp_sp,solo_sp,fan,pump
    snprintf(buf, sizeof(buf),
             "DATA,%d,%d,%u,%s,%.2f,%d,%.2f,%d,%d\n",
             temperature, humidity,
             luz_adc, luz_status,
             solo_percent,
             temp_setpoint, soil_setpoint,
             fan_state, pump_state);

    uart_puts(UART_ID, buf);
}


void process_uart_command(const char *cmd) {
    int new_temp_sp;
    double new_soil_sp;

    // Espera algo do tipo: SET,25,2000
    if (sscanf(cmd, "SET,%d,%lf", &new_temp_sp, &new_soil_sp) == 2) {
        temp_setpoint = new_temp_sp;
        soil_setpoint = new_soil_sp;
        uart_puts(UART_ID, "OK\n");
    } else {
        uart_puts(UART_ID, "ERR\n");
    }
}

void ler_entrada_anal(uint8_t pin, uint16_t* valor) {
    adc_select_input(pin);  // Seleciona o canal ADC
    *valor = adc_read();    // Lê valor entre 0 e 4095
    return;               // Retorna 0 para indicar sucesso
}

// espera enquanto o pino estiver no estado 'level', retorna tempo (us) até mudar ou -1 se timeout
static int wait_for_level(int level, int timeout_us) {
    int count = 0;
    while ((gpio_get(DHT_PIN) == level)) {
        sleep_us(1);
        if (++count >= timeout_us) return -1; // timeout
    }
    return count; // microsegundos aproximados
}

int read_dht11(int *temperature, int *humidity) {
    uint8_t data[5] = {0};

    // Start: pull low por >=18ms
    gpio_set_dir(DHT_PIN, GPIO_OUT);
    gpio_put(DHT_PIN, 0);
    sleep_ms(20);

    // Pull high por 20-40us, depois virar entrada
    gpio_put(DHT_PIN, 1);
    sleep_us(30);
    gpio_set_dir(DHT_PIN, GPIO_IN);

    // Aguarda resposta: primeiro o sensor puxa LOW (~80us) depois HIGH (~80us)
    if (wait_for_level(1, TIMEOUT_US) == -1) return 0; // espera terminar do pull-up do host
    if (wait_for_level(0, TIMEOUT_US) == -1) return 0; // DHT baixa ~80us (start)
    if (wait_for_level(1, TIMEOUT_US) == -1) return 0; // DHT sobe ~80us (prelúdio)

    // Agora lê 40 bits: cada bit = 50us low + high pulse (26-28us -> 0 ; ~70us -> 1)
    for (int i = 0; i < 40; i++) {
        // espera o pulso LOW de ~50us
        if (wait_for_level(0, TIMEOUT_US) == -1) return 0;

        // medir duração do pulso HIGH que segue (bit)
        int high_time = 0;
        while (gpio_get(DHT_PIN) == 1) {
            sleep_us(1);
            if (++high_time >= TIMEOUT_US) return 0;
        }

        int byte_index = i / 8;
        data[byte_index] <<= 1;
        // Se high_time > ~40 us consideramos '1'. Use 40-50 como limiar.
        if (high_time > 40) data[byte_index] |= 1;
    }

    // Verifica checksum
    uint8_t checksum = (data[0] + data[1] + data[2] + data[3]) & 0xFF;
    if (checksum != data[4]) {
        // debug: imprime bytes lidos
        printf("Checksum falhou. Bytes: %02X %02X %02X %02X %02X (ck=%02X)\n",
               data[0], data[1], data[2], data[3], data[4], checksum);
        return 0;
    }

    *humidity = data[0];         // DHT11 -> inteiro em data[0]
    *temperature = data[2];      // DHT11 -> inteiro em data[2]

    return 1;
}

int main() {
    stdio_init_all();     // Inicializa comunicação USB serial

    adc_init();           // Inicializa ADC
    adc_gpio_init(LIGHT_SENSOR_PIN);    // Configura GPIO26 (ADC0)
    adc_gpio_init(UM_SENSOR_PIN);    // Configura GPIO27 (ADC1)

    gpio_init(DHT_PIN);
    gpio_init(VENTILADOR);
    gpio_init(BOMBA);

    uart_init(UART_ID, BAUD_RATE);

    gpio_set_dir(DHT_PIN, GPIO_OUT);
    gpio_set_dir(VENTILADOR, GPIO_OUT);
    gpio_set_dir(BOMBA, GPIO_OUT);
    gpio_put(DHT_PIN, 1); // pull-up do host (o resistor externo faz o resto)
    gpio_set_function(UART_TX_PIN, GPIO_FUNC_UART);
    gpio_set_function(UART_RX_PIN, GPIO_FUNC_UART);

    printf("Iniciando comunicação Bluetooth...\n");

    static char rx_buffer[64];
    static int rx_index = 0;

    int temperature = 0;
    int humidity = 0;
    int l = 0;
    uint16_t analogValue = 0;

    while (true) {
        // Se receber algo do Bluetooth → imprime no console
                // Recebe comandos da IHM via Bluetooth (linha terminada em \n ou \r)
        while (uart_is_readable(UART_ID)) {
            char c = uart_getc(UART_ID);

            if (c == '\n' || c == '\r') {
                if (rx_index > 0) {
                    rx_buffer[rx_index] = '\0'; // termina string
                    process_uart_command(rx_buffer);
                    rx_index = 0;               // zera para próxima linha
                }
            } else {
                if (rx_index < (int)sizeof(rx_buffer) - 1) {
                    rx_buffer[rx_index++] = c;
                } else {
                    // overflow: descarta e reseta
                    rx_index = 0;
                }
            }
        }

        // Lê sensor de luz
        uint16_t luz_adc;
        ler_entrada_anal(0, &luz_adc);

        // Lê sensor de umidade do solo
        uint16_t soil_adc;
        ler_entrada_anal(1, &soil_adc);

        const char *luz_status;
        if (luz_adc < 325) {
            luz_status = "MUITO_CLARO";
        } else if (luz_adc < 800) {
            luz_status = "CLARO";
        } else if (luz_adc < 1800) {
            luz_status = "LUMINOSO";
        } else if (luz_adc < 3000) {
            luz_status = "PENUMBRA";
        } else {
            luz_status = "ESCURO";
        }

        double umi = -0.586*log(soil_adc) + 4.9514; // converte valor ADC para porcentagem aproximada
        if (umi < 0.0) umi = 0.0;
        if (umi > 1.0) umi = 1.0;

        // ==== Controle de umidade do solo ====
        int pump_state;
        if (umi < soil_setpoint) {
            pump_state = 1;
        } else {
            pump_state = 0;
        }
        gpio_put(BOMBA, pump_state);

        // ==== Controle de temperatura ====
        int fan_state;
        if (temperature > temp_setpoint) {
            fan_state = 1;
        } else {
            fan_state = 0;
        }
        gpio_put(VENTILADOR, fan_state);

        printf("Luz = %u (%s) | Solo = %.2f\n", luz_adc, luz_status, umi);

        // Lê sensor DHT11
        if (read_dht11(&temperature, &humidity)) {
            printf("|  Temperatura: %d°C\n", temperature);
        } else {
            printf("Falha na leitura do DHT11\n");
        }

        // ==== Telemetria ====
        static uint32_t counter = 0;
        counter++;
        if (counter % 1 == 0) {       // a cada ~500 ms
            send_telemetry(temperature, humidity,
                       luz_adc, luz_status,
                       umi,
                       fan_state, pump_state);
            }

        sleep_ms(500);         // Espera 500 ms

    }
}
