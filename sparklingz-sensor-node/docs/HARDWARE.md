# 5. Hardware specification

## 5.1. Sensor Node

Hardver:

- Seeed Studio XIAO ESP32-S3.
- Wio-SX1262 LoRa modul, fabrička B2B verzija za ESP32-S3.
- Analogni kapacitivni senzor vlažnosti zemljišta.
- DIY provodni senzor vlažnosti zemljišta sa dva eksera ili metalne elektrode.
- DS18B20 + KIT-01M temperaturni senzor.
- Jednoćelijska Li-ion/LiPo baterija sa zaštitom.
- Eksterni naponski razdelnik za merenje napona baterije.
- High-side load switch za uključivanje napajanja senzora.
- Odgovarajuća LoRa antena.

IMPORTANT:

Postoje tačno tri fizička senzora.

DIY senzor sa ekserima jeste provodni senzor vlažnosti zemljišta.

Ne postoji dodatni komercijalni provodni senzor.

Ne implementirati GY-BME280, BMP280 ili druge dodatne senzore.

## 5.2. Master Node

Hardver:

- Seeed Studio XIAO ESP32-S3.
- Wio-SX1262, fabrička B2B verzija.
- USB konekcija sa računarom.
- Odgovarajuća LoRa antena.

Master nema senzore.

Master se napaja preko USB-a i ne koristi deep sleep.

# 6. GPIO assignment

## 6.1. Sensor Node pinout

| XIAO pin | ESP32-S3 GPIO | Function |
|---|---:|---|
| D0 | 1 | Capacitive moisture ADC |
| D1 | 2 | Reserved / optional future polarity reversal |
| D2 | 3 | Reserved – boot strapping pin |
| D3 | 4 | Battery voltage ADC |
| D4 | 5 | Resistive moisture ADC |
| D5 | 6 | Resistive moisture excitation |
| D6 | 43 | DS18B20 OneWire DATA |
| D7 | 44 | Sensor power enable |
| D8 | 7 | LoRa SPI SCK |
| D9 | 8 | LoRa SPI MISO |
| D10 | 9 | LoRa SPI MOSI |

## 6.2. Reserved LoRa GPIO

| Function | GPIO |
|---|---:|
| SPI SCK | 7 |
| SPI MISO | 8 |
| SPI MOSI | 9 |
| SX1262 NSS | 41 |
| SX1262 RESET | 42 |
| SX1262 DIO1 | 39 |
| SX1262 BUSY | 40 |
| RF switch / RX enable | 38 |

Koristiti upstream konfiguraciju SX1262, uključujući RF switch i TCXO konfiguraciju.

Ne menjati funkcije radio pinova bez dokumentovanog razloga.

## 6.3. Board peripherals

| Function | GPIO |
|---|---:|
| Meshtastic user button | 21 |
| Meshtastic status LED | 48 |

Proveriti fizičku povezanost korisničkog dugmeta i LED-a na konkretnoj hardverskoj reviziji.

GPIO21 koristiti za servisni režim i opciono eksterno buđenje iz deep sleep-a, ako hardver i odabrani ESP-IDF to podržavaju.

## 6.4. Centralized definitions

```cpp
namespace SparklingzPins {

    constexpr int CAPACITIVE_ADC = 1;

    constexpr int RESERVED_ADC = 2;
    constexpr int RESERVED_STRAPPING = 3;

    constexpr int BATTERY_ADC = 4;

    constexpr int RESISTIVE_ADC = 5;
    constexpr int RESISTIVE_EXCITE = 6;

    constexpr int ONEWIRE_DATA = 43;
    constexpr int SENSOR_POWER = 44;

    constexpr int USER_BUTTON = 21;
    constexpr int USER_LED = 48;

    constexpr int LORA_SCK = 7;
    constexpr int LORA_MISO = 8;
    constexpr int LORA_MOSI = 9;

    constexpr int LORA_NSS = 41;
    constexpr int LORA_RESET = 42;
    constexpr int LORA_DIO1 = 39;
    constexpr int LORA_BUSY = 40;
    constexpr int LORA_RF_SW = 38;
}
```

Centralizovati pinove u `SparklingzBoardConfig.h` ili ekvivalentnom board configuration fajlu.

## 6.5. Physical wiring restrictions

Senzore povezivati direktno na XIAO ESP32-S3 GPIO pinove.

Wio-SX1262 povezivati preko fabričkog B2B konektora.

Ne pretpostavljati da odgovarajući bočni pinovi dve fizički spojene pločice imaju iste električne funkcije.

Ne povezivati bočne pinove obe pločice zajedničkim zalemljenim headerima bez prethodne provere električne šeme.

D5, D6 i D7 oznake na Wio-SX1262 pločici ne treba tretirati kao garantovano dostupne XIAO GPIO priključke.

Pre finalnog sklapanja proveriti kontinuitet multimetrom.

## 6.6. GPIO conflict resolution

Kreirati namenski Sensor Node board variant izveden iz Meshtastic `seeed_xiao_s3` varijante.

Onemogućiti konfliktne funkcionalnosti:

- GPS_L76K.
- GPS standby na GPIO1.
- GPS UART na GPIO43 i GPIO44.
- I2C SDA na GPIO5.
- I2C SCL na GPIO6.
- OLED initialization.
- Automatic I2C sensor discovery.
- Standard battery ADC configuration.
- Nepotrebne standardne telemetry module.
- UART0 external GPIO routing.
- Bluetooth.
- Wi-Fi.

Koristiti native USB za debug i servis.

GPIO43 je podrazumevani UART0 TX i može imati aktivnosti tokom bootovanja. Proveriti da boot-time ponašanje ne utiče na DS18B20 niti izaziva parazitsko napajanje.

GPIO44 mora imati definisano bezbedno stanje tokom bootovanja i deep sleep-a.

# 7. Sensor power management
