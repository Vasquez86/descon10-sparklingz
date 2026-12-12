# SPARKLINGZ
## Complete Firmware Implementation Specification v1.3

This specification supersedes all previous Sparklingz specifications and hardware addendums.

# 1. Cilj projekta

Implementirati energetski efikasnu distribuiranu LoRa mrežu za monitoring zemljišta, koristeći Meshtastic firmware i Meshtastic Module API kao osnovu komunikacionog sistema.

Sistem se sastoji od dva tipa uređaja:

- **Sensor Node** – baterijski uređaj koji periodično uzorkuje senzore, akumulira merenja u RTC RAM-u i periodično ih šalje master uređaju.
- **Master Node** – permanentno aktivan LoRa gateway povezan preko USB-a sa računarom, koji prima podatke, registruje uređaje, upravlja njihovom konfiguracijom, sinhronizuje vreme i potvrđuje prijem podataka.

Oba uređaja koriste identičnu mikrokontrolersku i radio platformu, ali različite firmware implementacije.

Glavni prioriteti:

1. Maksimalna autonomija baterije.
2. Minimalno vreme aktivnog radija.
3. Pouzdana isporuka senzorskih podataka.
4. Minimalno korišćenje Flash memorije.
5. Sinhronizovano uzorkovanje.
6. Daljinska konfiguracija senzorskih uređaja.
7. Jednostavno dodavanje novih nodova.
8. Poštovanje regionalnih LoRa ograničenja.
9. Modularnost, testabilnost i održivost implementacije.

# 2. Workspace restrictions – MANDATORY

Postojeći inicijalni direktorijum predstavlja READ-ONLY referencu.

Zabranjeno je:

- Menjati njegove fajlove.
- Brisati ili premeštati njegove fajlove.
- Menjati njegov Git repository, branch, remote ili commit history.
- Generisati build artefakte unutar njega.
- Instalirati zavisnosti unutar njega.

Kreirati dva nova direktorijuma na istom nivou kao inicijalni direktorijum:

```text
workspace/
├── initial-project/          # STRICTLY READ ONLY
├── sparklingz-sensor-node/
└── sparklingz-master-node/
```

Naziv `initial-project` predstavlja stvarni postojeći direktorijum, bez obzira na njegovo ime.

Oba nova projekta moraju biti samostalno kompajlabilna.

Ako inicijalni direktorijum sadrži Meshtastic firmware, koristiti ga kao osnovu za nezavisne kopije.

U suprotnom, preuzeti odgovarajuću stabilnu verziju Meshtastic firmware-a.

Oba projekta moraju koristiti isti upstream commit SHA.

Ne koristiti simboličke linkove prema inicijalnom direktorijumu.

Ne kreirati treći zajednički projektni direktorijum.

Zajednički Sparklingz protocol source code kopirati u oba projekta i implementirati skriptu koja proverava njihovu međusobnu kompatibilnost i identičnost.

# 3. Technology stack

```yaml
project: Sparklingz
language: C++
build_system: PlatformIO

base_firmware: Meshtastic
base_api: Meshtastic Module API

microcontroller: ESP32-S3
board: Seeed Studio XIAO ESP32-S3
radio: Wio-SX1262 B2B

region: EU_868
default_modem_preset: MEDIUM_FAST

application_port: PRIVATE_APP
application_port_number: 256
serialization: Custom binary protocol

sensor_storage: RTC RAM
failed_delivery_storage: Flash filesystem
persistent_configuration: NVS

master_host_interface: USB Serial
```

Koristiti postojeći Meshtastic:

- Module API.
- Radio driver.
- Packet routing.
- Packet scheduling.
- Channel access.
- Regional radio configuration.
- Duty cycle enforcement.
- Client API.

Ne implementirati nezavisni LoRa transportni stack.

Minimalne izmene Meshtastic core-a dozvoljene su kada su neophodne za:

- Sampling-only boot path.
- Deep sleep.
- Radio lifecycle management.
- GPIO ownership.
- Duty cycle persistence.
- Isključivanje nepotrebnih podsistema.

Svaku izmenu upstream koda dokumentovati.

# 4. System architecture

```text
┌───────────────────────────────────┐
│              COMPUTER             │
│                                   │
│ Future backend, database and UI   │
└─────────────────┬─────────────────┘
                  │ USB Serial
┌─────────────────▼─────────────────┐
│            MASTER NODE            │
│                                   │
│ XIAO ESP32-S3 + Wio-SX1262        │
│ Always-on LoRa                    │
│ Registry / Config / ACK / Time    │
└─────────────────┬─────────────────┘
                  │
            Meshtastic LoRa
                  │
        ┌─────────┼─────────┐
        │         │         │
     SENSOR 1  SENSOR 2  SENSOR N
        │         │         │
     RTC RAM   RTC RAM   RTC RAM
     Backlog   Backlog   Backlog
     Battery   Battery   Battery
```

Sensor nodovi nisu permanentni mesh repeateri, jer najveći deo vremena provode u deep sleep-u.

MVP mora podržavati direktnu komunikaciju između senzora i mastera.

Kompatibilnost sa dodatnim permanentno aktivnim Meshtastic repeaterima očuvati gde je moguće.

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

Senzori ne smeju biti permanentno napajani.

Koristiti eksterni active-high high-side load switch, kontrolisan preko GPIO44.

```text
XIAO 3.3V
     │
HIGH-SIDE LOAD SWITCH ◄── GPIO44
     │
     ├── Capacitive sensor VCC
     │
     └── DS18B20 VCC
```

DIY provodni senzor dobija kratkotrajnu pobudu direktno preko GPIO6 i referentnog otpornika.

GPIO44 mora imati eksterni pull-down, kako bi napajanje senzora ostalo isključeno tokom:

- Resetovanja.
- Bootovanja.
- Deep sleep-a.
- Neočekivanih firmware grešaka.

Ne napajati senzorske module direktno iz GPIO44.

GPIO44 predstavlja samo upravljački signal.

Implementirati:

```cpp
class SensorPowerManager {
public:
    void powerOn();
    void powerOff();
    bool isPowered() const;
    void prepareForDeepSleep();
};
```

Pre gašenja napajanja:

- Završiti OneWire komunikaciju.
- Isključiti pobudu provodnog senzora.
- Postaviti signalne pinove u bezbedna stanja.
- Sprečiti parazitsko napajanje preko ADC i OneWire linija.

Proveriti stvarnu potrošnju load switch-a u isključenom stanju.

# 8. Sampling procedure

```text
WAKE
  │
Restore RTC state
  │
Enable sensor power
  │
Start sensor stabilization
  │
Start DS18B20 conversion
  │
Read capacitive moisture
  │
Read resistive moisture
  │
Read DS18B20 temperature
  │
Disable sensor power
  │
Read battery voltage
  │
Create sensor snapshot
  │
Append snapshot to RTC RAM
  │
Check report triggers
  │
Deep sleep or reporting
```

Gde je moguće, paralelizovati vreme DS18B20 konverzije sa očitavanjem drugih senzora.

Greška pojedinačnog senzora ne sme prekinuti kompletan sampling ciklus.

Senzori ne moraju biti očitani u istom fizičkom mikrosekundu, ali moraju predstavljati jedan logički snapshot sa zajedničkim timestamp-om.

# 9. Capacitive soil moisture sensor

Pin:

```text
D0 / GPIO1 / ADC1_CH0
```

Povezivanje:

```text
Sensor VCC → switched sensor supply
Sensor GND → common GND
Sensor AO  → GPIO1
```

Koristiti:

- ADC calibration.
- Multiple ADC samples.
- Median ili trimmed mean filtering.
- Configurable stabilization time.
- ADC saturation detection.

Skladištiti filtriranu sirovu ADC vrednost kao `uint16_t`.

Podrazumevana ADC rezolucija: 12 bit.

Ne izračunavati proizvoljan procenat vlažnosti zemljišta.

Kalibracija, normalizacija i izračunavanje procenata vlažnosti izvršavaće se u budućoj aplikaciji na računaru.

Proveriti naponski opseg analognog izlaza konkretnog senzora.

Ne povezivati 5 V analogni izlaz direktno na ESP32-S3.

# 10. DIY resistive soil moisture sensor

Ovo je jedini provodni senzor vlažnosti zemljišta.

Ne implementirati dodatnu klasu za komercijalni provodni senzor.

## 10.1. Electrical circuit

```text
GPIO6 / D5
      │
      R1 = 10 kΩ
      │
      ├──────── GPIO5 / D4 ADC
      │
   ELECTRODE A
      │
      SOIL
      │
   ELECTRODE B
      │
     GND
```

Materijal:

- Dva identična eksera ili elektrode od nerđajućeg čelika.
- Referentni otpornik od 10 kΩ, poželjno 1%.
- Izolovani provodnici.
- Držač elektroda sa fiksnom geometrijom.

Početna geometrija:

```yaml
electrode_spacing_mm: 25
electrode_inserted_length_mm: 50
reference_resistance_ohms: 10000
```

Geometrija mora biti identična prilikom kalibracije i normalnog rada.

## 10.2. Measurement

```text
Configure GPIO6 as OUTPUT
Set GPIO6 HIGH
Wait for stabilization
Read GPIO5 multiple times
Calculate filtered ADC value
Set GPIO6 LOW
Set GPIO6 to INPUT without pull resistors
```

Vreme pobude mora biti minimalno potrebno za stabilno očitavanje.

Ne ostavljati jednosmerni napon na elektrodama tokom deep sleep-a.

Otpor zemljišta može se izračunati:

```text
Rsoil = Rreference × Vadc / (Vexcitation − Vadc)
```

Koristiti kalibrisane naponske vrednosti.

Obraditi:

- Open circuit.
- Short circuit.
- ADC saturation.
- Division by zero.
- Invalid measurements.

U aplikativni radio payload slati filtriranu ADC vrednost.

Izračunati otpor koristiti za servisnu dijagnostiku i kasniju analizu.

## 10.3. Optional polarity reversal

GPIO2 ostaje rezervisan za buduće unapređenje.

Moguće alternativno povezivanje:

```text
GPIO6
  │
  10 kΩ
  │
  ├──── GPIO5 ADC
  │
Electrode A
  │
 Soil
  │
Electrode B
  │
GPIO2
```

Forward measurement:

```text
GPIO6 = HIGH
GPIO2 = LOW
```

Reverse measurement:

```text
GPIO6 = LOW
GPIO2 = HIGH
```

Nakon oba merenja postaviti oba excitation pina u high-impedance stanje.

Otpornik ograničava struju u oba smera.

Ako se implementira ovaj režim, obraditi različite formule za izračunavanje otpora pri promeni polariteta i dokumentovati način objedinjavanja rezultata.

Ovaj režim smanjuje jednostranu elektrolizu i koroziju elektroda.

Za MVP zadržati jednostavnu šemu sa jednom elektrodom na GND-u.

Opcionalni režim ne sme automatski aktivirati GPIO2 bez odgovarajuće fizičke konfiguracije.

## 10.4. Calibration procedure

Koristiti uzorke istog zemljišta sa različitim poznatim količinama vode.

Referentna stanja:

1. Suvo zemljište.
2. Blago vlažno zemljište.
3. Umereno vlažno zemljište.
4. Vlažno zemljište.
5. Zasićeno zemljište.

Za precizniju kalibraciju koristiti poznatu masu suvog zemljišta i poznatu masu dodate vode.

Dokumentovati uticaj:

- Temperature.
- Saliniteta.
- Mineralnog sastava.
- Geometrije elektroda.
- Korozije.
- Dubine umetanja.

Kapacitivni i provodni senzor ne moraju davati identične rezultate, jer koriste različite fizičke principe.

# 11. DS18B20 soil temperature sensor

Hardver:

```text
DS18B20 + KIT-01M
```

Pin:

```text
D6 / GPIO43
```

Koristiti normalno trožično napajanje, ne parasite-power režim.

```text
Switched 3.3V ───────── VCC
      │
    4.7 kΩ
      │
GPIO43 ──────────────── DATA

Common GND ──────────── GND
```

Proveriti da li KIT-01M već sadrži pull-up otpornik.

Ne dodavati nepotreban paralelni pull-up.

Default resolution:

```yaml
ds18b20_resolution_bits: 10
```

Maksimalno očekivano vreme konverzije pri 10-bitnoj rezoluciji približno je 187,5 ms.

Koristiti odgovarajuću OneWire i DS18B20 biblioteku kompatibilnu sa odabranom Meshtastic verzijom.

Temperaturu čuvati u stotim delovima stepena Celzijusa:

```cpp
int16_t temperatureCentiDegrees;
```

Primer:

```text
23.25 °C → 2325
-5.50 °C → -550
```

Obraditi:

- Missing sensor.
- CRC failure.
- Conversion timeout.
- Invalid scratchpad.
- Power-on default reading.
- Nevalidan temperaturni opseg.

Ne čuvati grešku biblioteke kao stvarnu temperaturu.

Po isključenju napajanja postaviti OneWire GPIO u stanje koje sprečava parazitsko napajanje senzora.

# 12. Battery monitoring

XIAO ESP32-S3 nema fabrički povezanu battery ADC liniju.

Implementirati eksterni naponski razdelnik.

```text
BAT+
  │
  1 MΩ
  │
  ├──────── GPIO4 / D3 ADC
  │
  ├── 100 nF ── GND
  │
  330 kΩ
  │
 GND
```

```yaml
battery_adc_gpio: 4
battery_adc_channel: ADC1_CH3

divider_top_resistance: 1000000
divider_bottom_resistance: 330000
divider_multiplier: 4.030303

battery_max_voltage_mv: 4200
low_battery_threshold_percent: 10
```

Stalna potrošnja razdelnika pri 4,2 V iznosi približno 3,16 µA.

Koristiti:

- ADC calibration.
- Appropriate ADC attenuation.
- Multiple ADC readings.
- Filtering.
- Configurable divider multiplier.
- Battery voltage calibration.

Zbog visokog otpora razdelnika koristiti kondenzator na ADC ulazu i odgovarajuće vreme stabilizacije.

Čuvati:

```cpp
uint16_t batteryMillivolts;
uint8_t batteryPercentage;
```

Battery percentage izračunavati pomoću konfigurabilne discharge lookup tabele odgovarajućeg tipa baterije.

Procenat baterije predstavlja procenu, ne precizno coulomb-counting merenje.

Sprečiti da Meshtastic standardni battery monitor istovremeno koristi konfliktne pinove ili daje netačne rezultate.

# 13. Sensor measurement data model

Svako uzorkovanje generiše jedan kompletan snapshot.

```cpp
struct SensorSample {
    uint32_t sampleId;
    uint32_t timestamp;

    uint16_t capacitiveMoistureRaw;
    uint16_t resistiveMoistureRaw;

    int16_t temperatureCentiDegrees;

    uint16_t batteryMillivolts;
    uint8_t batteryPercentage;

    uint8_t statusFlags;
};
```

Wire format:

| Field | Size |
|---|---:|
| sampleId | 4 B |
| timestamp | 4 B |
| capacitiveMoistureRaw | 2 B |
| resistiveMoistureRaw | 2 B |
| temperatureCentiDegrees | 2 B |
| batteryMillivolts | 2 B |
| batteryPercentage | 1 B |
| statusFlags | 1 B |
| TOTAL | 18 B |

Status flags:

```text
Bit 0 – Capacitive sensor invalid
Bit 1 – Resistive sensor invalid
Bit 2 – DS18B20 temperature invalid
Bit 3 – Battery measurement invalid
Bit 4 – Low battery
Bit 5 – Timestamp not synchronized
Bit 6 – Reserved
Bit 7 – Reserved
```

Koristiti eksplicitnu little-endian binarnu serijalizaciju.

Ne koristiti:

- JSON preko LoRa.
- Base64.
- Floating-point wire values.
- Direktni memcpy C++ struktura kao wire format.

C++ struktura može imati padding. Veličina serijalizovanog formata nije nužno jednaka `sizeof(SensorSample)`.

# 14. Sensor Node state machine

```cpp
enum class SensorNodeState {
    BOOT,
    RESTORE_STATE,

    UNPROVISIONED,
    JOIN_NETWORK,

    SAMPLING,
    STORE_RTC,
    CHECK_BATTERY,
    CHECK_REPORT_SCHEDULE,

    PREPARE_REPORT,
    CHECK_DUTY_CYCLE,

    RADIO_INITIALIZATION,
    TRANSMIT_REPORT,
    WAIT_TX_COMPLETION,

    WAIT_ACK_CONFIG,
    PROCESS_ACK,

    STORE_UNCONFIRMED_TO_FLASH,
    EXPIRE_OLD_BACKLOG,

    RADIO_SHUTDOWN,

    LOW_BATTERY_PROTECTION,
    DEEP_SLEEP,
    SERVICE_MODE
};
```

State machine mora biti:

- Deterministička.
- Testabilna.
- Otporna na resetovanje.
- Bez neograničenih blocking petlji.
- Sa jasno definisanim timeout-ima.

# 15. Sampling-only fast boot path – CRITICAL

Najvažniji zahtev za autonomiju baterije.

Sensor Node mora imati dva fundamentalno različita načina buđenja:

```text
SAMPLING-ONLY WAKEUP
FULL COMMUNICATION WAKEUP
```

Sampling-only wakeup:

```text
ESP32 wakeup
    │
Restore RTC state
    │
Initialize only required sensor peripherals
    │
Sample sensors
    │
Store snapshot in RTC RAM
    │
Check battery and schedule
    │
ESP32 deep sleep
```

Tokom ovog ciklusa ne sme se:

- Inicijalizovati kompletan Meshtastic mesh stack.
- Inicijalizovati LoRa radio bez potrebe.
- Resetovati SX1262.
- Aktivirati LoRa RX.
- Aktivirati LoRa TX.
- Pokretati Bluetooth.
- Pokretati Wi-Fi.
- Pokretati GPS.
- Pokretati standardna telemetrija.
- Slati NodeInfo poruke.
- Nepotrebno montirati filesystem.
- Upisivati senzorska merenja u Flash.

Analizirati stvarni Meshtastic boot sequence i implementirati early execution path.

Ako Module API nije dovoljan, dozvoljene su minimalne izmene Meshtastic core boot procesa.

Ne implementirati drugi nezavisni SX1262 driver.

SX1262 mora prethodno biti postavljen u odgovarajuće sleep stanje.

Pre ESP32 deep sleep-a obezbediti bezbedna stanja radio kontrolnih pinova, kako floating GPIO ili resetovanje ESP32 ne bi slučajno probudili radio.

Tokom cold boot-a dozvoljena je neophodna inicijalizacija kojom se uspostavlja poznato bezbedno stanje radija.

SX1262 sleep nije isto što i fizičko isključivanje napajanja. Za postojeći hardver koristiti radio sleep, a stvarnu potrošnju proveriti merenjem.

# 16. Wake reasons

```cpp
enum class WakeReason {
    SAMPLING,
    SCHEDULED_REPORT,
    LOW_BATTERY_REPORT,
    BUFFER_FULL_REPORT,
    ACK_WINDOW,
    NETWORK_JOIN,
    SERVICE_MODE
};
```

RTC state mora sačuvati razlog sledećeg planiranog buđenja.

Ako su sampling i reporting zakazani za isti trenutak, prvo izvršiti uzorkovanje, a zatim reporting.

Izbegavati dupliranje uzoraka prilikom ponovnog buđenja ili korekcije vremena.

# 17. Time synchronization

Master predstavlja vremenski autoritet.

Master dobija UTC vreme od računara preko USB interfejsa.

Koristiti Unix UTC timestamps.

Node configuration mora sadržati:

```cpp
struct SamplingSchedule {
    uint32_t samplingEpoch;
    uint32_t samplingIntervalSeconds;

    uint32_t reportingEpoch;
    uint32_t reportingIntervalSeconds;

    uint32_t transmissionSlotOffsetSeconds;
    uint32_t transmissionSlotDurationSeconds;

    uint32_t ackWindowSeconds;
};
```

Default:

```yaml
sampling_interval_seconds: 60
reporting_interval_seconds: 900

minimum_sampling_interval_seconds: 10

ack_window_seconds: 60
maximum_ack_window_seconds: 300
```

Sampling epoch predstavlja nulto vreme uzorkovanja.

Reporting epoch predstavlja nulto vreme javljanja.

Sledeće vreme događaja računati na osnovu apsolutnog rasporeda, ne relativno od kraja prethodnog izvršavanja.

```text
nextEvent =
    epoch + (floor((currentTime - epoch) / interval) + 1)
    × interval
```

Obraditi epoch u budućnosti, integer overflow i korekcije vremena.

Ne izmišljati timestampove.

Ako UTC vreme nije validno:

- Koristiti relativni monotoni raspored.
- Označiti uzorke odgovarajućim status flag-om.
- Sačuvati relativnu starost gde je moguće.
- Pokušati sinhronizaciju sa masterom.

Koristiti clock-drift guard intervale.

Airtime accounting ne sme zavisiti od UTC sata koji master može naknadno korigovati. Za duty cycle koristiti zasebnu monotonic time osnovu koja preživljava deep sleep.

# 18. RTC RAM storage – CRITICAL

RTC RAM je primarno i jedino skladište međumerenja.

```text
SAMPLE → RTC RAM → DEEP SLEEP
```

Između dva ciklusa javljanja zabranjeno je upisivanje novih senzorskih merenja u Flash.

Implementirati:

```cpp
class RTCStorage {
public:
    bool initialize();
    bool validate();

    bool append(const SensorSample& sample);

    size_t count() const;
    size_t capacity() const;

    bool isFull() const;
    bool isAlmostFull() const;

    void removeAcknowledgedSamples();
};
```

Početni RTC memorijski budžet:

```yaml
rtc_memory_budget_bytes: 6144
buffer_full_threshold_percent: 95
```

RTC state uključuje:

- Senzorska merenja.
- Storage metadata.
- Magic number.
- Storage version.
- Integrity check.
- Sample counter.
- Packet counter.
- Batch counter.
- Generation identifier.
- Wake reason.
- Sampling schedule.
- Reporting schedule.
- Time synchronization state.
- Duty cycle history.
- Low-battery latch.
- Pending report metadata.

ESP32-S3 ima RTC memorijske regione koji mogu preživeti deep sleep.

Ne pretpostavljati da je kompletna RTC memorija dostupna aplikaciji.

Proveriti stvarni kapacitet kroz linker map fajl.

Teorijski maksimum pri budžetu od 6144 B i veličini serijalizovanog uzorka od 18 B iznosi 341 uzorak, bez metapodataka.

Stvarni kapacitet mora biti izračunat nakon rezervisanja prostora za sve ostale RTC strukture.

# 19. RTC buffer-full behavior

Ako RTC buffer dostigne 95% kapaciteta:

```text
Trigger BUFFER_FULL_REPORT
```

Ako postoji dovoljan duty cycle budžet, pokrenuti prinudno slanje.

Ako slanje nije dozvoljeno:

- Ne kršiti duty cycle.
- Ne prebacivati još neposlata merenja u Flash.
- Zadržati postojeća RTC merenja.
- Privremeno zaustaviti dodavanje novih uzoraka kada je buffer pun.
- Evidentirati broj propuštenih uzorkovanja.

Master mora unapred validirati odnos sampling i reporting intervala, tako da normalna konfiguracija ne može popuniti RTC buffer pre vremena slanja.

# 20. Flash backlog – FAILED DELIVERY ONLY

Flash je isključivo skladište senzorskih podataka za koje je pokušano slanje, ali isporuka nije potvrđena.

Flash nije:

- Redovni sampling buffer.
- Primarno skladište.
- Periodični backup RTC memorije.
- Skladište svakog novog senzorskog uzorka.

Mandatory behavior:

### Successful delivery

```text
RTC: [1,2,3,4,5]

Transmit all packets
Receive valid ALL_RECEIVED ACK

RTC: EMPTY
FLASH: UNCHANGED
```

### Partial delivery

```text
RTC: [1,2,3,4,5]

Transmit all packets
ACK confirms [1,3,5]
ACK misses [2,4]

RTC: EMPTY
FLASH: [2,4]
```

### ACK timeout

```text
RTC: [1,2,3,4,5]

Transmit all packets
No valid application ACK

FLASH: [1,2,3,4,5]
RTC: EMPTY
```

RTC se briše tek nakon uspešno potvrđenog Flash commit-a.

### Next report

```text
FLASH: [2,4]
RTC:   [6,7,8,9]

Transmit new and old packets

ACK confirms [2,6,7,9]
ACK misses [4,8]

FLASH: [4,8]
RTC: EMPTY
```

### Duty cycle prevents transmission

```text
RTC: [1,2,3,4,5]

Only packets [1,2] transmitted

Packet 1 acknowledged
Packet 2 unconfirmed
Packets [3,4,5] not transmitted

FLASH: [2]
RTC: [3,4,5]
```

Nepokušani paketi ostaju u RTC memoriji.

Stavljanje paketa u radio TX queue samo po sebi ne predstavlja izvršeni pokušaj radio isporuke.

# 21. Flash backlog implementation

Koristiti postojeći Meshtastic-kompatibilan filesystem, po mogućnosti LittleFS.

Implementirati append-only binary journal sa:

- CRC proverom.
- Record version.
- Packet identity.
- Original sample timestamps.
- Power-loss recovery.
- Idempotent writes.
- Acknowledgement records.
- Controlled compaction.

```cpp
class FlashBacklog {
public:
    bool initialize();

    bool storeUnconfirmedPacket(const ReportPacket& packet);

    bool contains(const PacketIdentity& identity);

    bool acknowledgePacket(const PacketIdentity& identity);

    size_t count() const;

    void expireOldSamples();

    bool compact();
};
```

Maximum retention:

```yaml
failed_delivery_retention_seconds: 86400
```

Starost se računa od originalnog vremena uzorkovanja, ne od vremena poslednjeg pokušaja slanja.

Retransmisija ne produžava retention period.

Ako paket sadrži i istekle i neistekle uzorke:

- Ukloniti istekle uzorke.
- Prepakovati preostale.
- Dodeliti novi packet identity.
- Sačuvati originalne sample identity vrednosti.

Ne duplirati postojeće backlog zapise.

Ne formatirati filesystem automatski kada postoji mount ili integrity greška.

Ako Flash zapis ne uspe, sačuvati originalne podatke u RTC-u.

Nakon gubitka napajanja bez validnog vremena, sinhronizovati vreme pre retransmisije podataka čija starost nije poznata.

Ako se starost ne može pouzdano utvrditi, dokumentovati konzervativnu retention politiku koja ne dozvoljava neograničeno čuvanje podataka.

NVS koristiti samo za trajnu konfiguraciju, registraciju, identitet i neophodne kontrolne metapodatke.

# 22. Reporting lifecycle

```text
REPORT TRIGGER
      │
Restore retained state
      │
Check available duty cycle
      │
Wake LoRa radio
      │
Load eligible Flash backlog
      │
Prepare report manifest
      │
Packetize RTC samples
      │
Send new RTC data
      │
Send eligible Flash backlog
      │
Send REPORT_END
      │
Wait for actual TX completion
      │
Enter ACK receive window
      │
 ┌────┴─────────────┐
 │                  │
Valid ACK         Timeout
 │                  │
Process ACK       Persist attempted
and config        unconfirmed packets
 │                  │
 └────┬─────────────┘
      │
Shutdown radio
      │
Calculate next wakeup
      │
Deep sleep
```

Default reporting priority:

1. Nova RTC merenja.
2. Najstariji nepotvrđeni podaci iz Flash-a.

Ne slati backlog bez ograničenja.

Poštovati raspoloživi airtime i dodeljeni transmission slot.

Ako kompletan backlog ne može biti poslat, preostali deo ostaje za sledeći ciklus.

# 23. Sparklingz communication protocol

Koristiti Meshtastic `PRIVATE_APP`, PortNum 256.

Protocol version:

```yaml
protocol_version: 1
```

Implementirati custom binary protocol preko Module API-ja.

```cpp
enum class MessageType : uint8_t {
    JOIN_REQUEST = 1,
    JOIN_ACCEPT = 2,

    SENSOR_DATA = 3,
    REPORT_END = 4,

    ACK_CONFIG = 5,
    BROADCAST_ACK_CONFIG = 6,

    LOW_BATTERY_ALERT = 7,

    CONFIG_REQUEST = 8,
    TIME_SYNC = 9,

    REPORT_MANIFEST = 10,
    STATUS = 11,
    CONFIG_APPLIED = 12
};
```

Sve poruke moraju biti validirane pre obrade.

Nepodržana protocol version ne sme izazvati promenu konfiguracije ili brisanje podataka.

Koristiti iste protocol definicije i codec u oba projekta.

# 24. Application identity

Ne koristiti Meshtastic packet ID kao aplikativni identifikator.

Definisati:

```text
nodeId
generationId
sampleId
batchId
reportId
packetId
packetIndex
packetCount
```

### Node ID

Stabilni identitet fizičkog uređaja.

Može koristiti Meshtastic node identity.

### Generation ID

Identifikator generacije brojača.

Mora sprečiti kolizije nakon cold boot-a, gubitka RTC stanja ili restartovanja brojača.

### Sample ID

Monotono rastući identifikator merenja unutar generacije.

### Batch ID

Identifikator originalne grupe merenja i paketa.

### Report ID

Identifikator konkretnog ciklusa komunikacije, koji može uključivati stare i nove batch-eve.

### Packet ID

Aplikativni identifikator konkretnog paketa.

### Packet index and count

Redni broj i ukupan broj paketa unutar originalnog batch-a.

Jedinstveni sample identity:

```text
nodeId + generationId + sampleId
```

Jedinstveni packet identity:

```text
nodeId + generationId + packetId
```

Retransmisija identičnog aplikativnog paketa mora zadržati originalni packet identity.

Meshtastic transportni ID mora biti odgovarajuće regenerisan za novi pokušaj slanja.

Master mora deduplikovati i pakete i pojedinačna merenja.

# 25. SENSOR_DATA wire format

```cpp
struct SensorDataHeader {
    uint8_t protocolVersion;
    uint8_t messageType;

    uint32_t generationId;
    uint32_t packetId;
    uint32_t batchId;

    uint16_t packetIndex;
    uint16_t packetCount;

    uint8_t sampleCount;
};
```

Serialized header size:

```text
19 bytes
```

Payload:

```text
SensorDataHeader
SensorSample[0]
SensorSample[1]
...
SensorSample[N-1]
```

Default application payload budget:

```yaml
application_payload_limit_bytes: 200
```

Bez dodatnog autentifikacionog taga:

```text
Header:           19 B
10 measurements: 180 B
Total:           199 B
```

Ako se koristi authentication tag od 16 bajtova:

```text
Header:           19 B
9 measurements:  162 B
Authentication:   16 B
Total:           197 B
```

Broj merenja po paketu ne hardkodovati.

Izračunavati ga na osnovu stvarnog payload budžeta:

```text
samplesPerPacket =
    floor(
        (payloadLimit - headerSize - authenticationOverhead)
        / serializedSampleSize
    )
```

Proveriti stvarna ograničenja odabranog Meshtastic firmware-a, uključujući protobuf overhead i encryption overhead.

Ne pretpostavljati da je svih 255 LoRa bajtova dostupno aplikaciji.

# 26. Report manifest

Pre slanja podataka poslati `REPORT_MANIFEST`.

Manifest mora identifikovati:

```text
reportId
nodeId
expectedPacketIdentities
originalBatchIdentities
newPacketCount
backlogPacketCount
```

Koristiti kompaktne packet identity opsege i bitmape gde je moguće.

Ako manifest ne staje u jedan paket, implementirati fragmentaciju.

Master mora biti sposoban da detektuje nedostajuće pakete čak i ako nije primio prvi ili poslednji SENSOR_DATA paket.

Po završetku slanja poslati `REPORT_END`.

Razlikovati:

```text
Planned packets
Queued packets
Attempted packets
Completed transmissions
Acknowledged packets
```

Ako manifest ili REPORT_END nedostaje, master može potvrditi eksplicitno primljene pakete, ali ne sme pretpostaviti da je primio kompletan report.

# 27. Application ACK protocol

Standardni Meshtastic transport ACK nije dovoljan za brisanje podataka.

Implementirati Sparklingz application-level ACK.

ACK mora identifikovati:

```text
nodeId
generationId
reportId
batchId where applicable
packet identities or ranges
received/missing bitmap
ackStatus
```

```cpp
enum class AckStatus {
    ALL_RECEIVED,
    PARTIAL_RECEIVED,
    NONE_RECEIVED
};
```

### ALL_RECEIVED

Brisati samo pakete obuhvaćene odgovarajućim report-om i eksplicitnom potvrdom.

### PARTIAL_RECEIVED

Potvrđene pakete ukloniti.

Nepotvrđene pokušane RTC pakete prebaciti u Flash.

Postojeće nepotvrđene Flash pakete zadržati.

### ACK_TIMEOUT

Pokušane, ali nepotvrđene RTC pakete upisati u Flash.

Nepokušane RTC pakete zadržati u RTC-u.

Postojeći Flash backlog ostaviti nepromenjenim.

Ponovljeni ACK mora biti idempotentan.

Nevalidan, zastareo ili pogrešno adresiran ACK ne sme izazvati brisanje podataka.

Default retransmission strategy:

```yaml
retransmission: next_scheduled_reporting_cycle
```

# 28. ACK_CONFIG message

Master treba da može jednom porukom da:

- Potvrdi prijem.
- Navede nedostajuće pakete.
- Promeni konfiguraciju.
- Sinhronizuje vreme.

Logičke sekcije:

```text
ACK_CONFIG
 ├── ACK section
 ├── Configuration section
 └── Time synchronization section
```

Svaka sekcija mora imati oznaku prisustva.

Konfiguracioni deo:

```cpp
struct NodeConfiguration {
    uint32_t configVersion;

    uint32_t samplingEpoch;
    uint32_t samplingIntervalSeconds;

    uint32_t reportingEpoch;
    uint32_t reportingIntervalSeconds;

    uint32_t transmissionSlotOffsetSeconds;
    uint32_t transmissionSlotDurationSeconds;

    uint32_t ackWindowSeconds;

    uint32_t masterTimestamp;

    uint8_t lowBatteryThresholdPercentage;
    uint16_t criticalBatteryMillivolts;

    uint16_t targetDutyCyclePermille;
};
```

Configuration section nije implicitna potvrda prijema.

ACK obradu i konfiguraciju tretirati nezavisno.

Konfiguraciju prihvatiti samo ako:

- Dolazi od autorizovanog mastera.
- Ima validnu protocol version.
- Ima odgovarajuću config version.
- Ima validne intervale.
- Ne može dovesti do normalnog overflow-a RTC buffer-a.
- Ne zaobilazi regionalna radio ograničenja.
- Prođe odgovarajuću autentifikaciju.

NVS ažurirati samo ako se konfiguracija stvarno promenila.

# 29. Broadcast ACK and configuration

Master mora podržavati grupno potvrđivanje prijema.

Primer:

```text
BROADCAST_ACK_CONFIG

NODE_A / REPORT_15 / ALL_RECEIVED
NODE_B / REPORT_27 / ALL_RECEIVED
NODE_C / REPORT_32 / ALL_RECEIVED
```

Ako je NODE_D izgubio pojedine pakete:

```text
UNICAST_ACK_CONFIG

NODE_D
REPORT_19
MISSING [2,4]
```

Master može uključiti partial ACK i u broadcast ako payload to dozvoljava.

Nod koji nije eksplicitno naveden u broadcast-u nije dobio potvrdu.

Takav nod nastavlja slušanje do isteka svog ACK window-a.

Ako broadcast ne staje u jedan paket, fragmentirati poruku.

Prijem jednog fragmenta ne potvrđuje sadržaj drugih fragmenata.

Podržati:

- Global configuration.
- Per-node configuration.
- Configuration versioning.
- Individual overrides.

Individualna konfiguracija ima prednost nad globalnom konfiguracijom.

# 30. Multi-node synchronization

Svi senzori treba da mogu uzorkovati prema istom nultom vremenu.

Međutim, fizičke radio transmisije ne smeju namerno počinjati istovremeno.

Implementirati TDMA-like application scheduler.

Primer:

```text
12:00:00  Common sampling event

12:00:05  NODE_A transmission slot
12:00:20  NODE_B transmission slot
12:00:35  NODE_C transmission slot
12:00:50  NODE_D transmission slot

12:01:10  Master broadcast ACK
12:01:20  Individual ACK messages
```

Ova vremena su ilustrativna.

Master dodeljuje slotove prema:

- LoRa preset-u.
- Maksimalnom broju paketa.
- Stvarnom airtime-u.
- Channel access delay-u.
- Clock drift-u.
- Guard intervalima.
- ACK periodu.
- Duty cycle ograničenjima.

Ne dozvoliti preklapanje planiranih slotova.

Meshtastic channel access mora ostati aktivan.

Nod ne sme nastaviti nekontrolisano emitovanje nakon isteka svog slota.

Prinudna javljanja zbog baterije ili popunjenosti RTC-a moraju koristiti channel access i odgovarajući randomized delay ili rezervisani emergency slot.

# 31. ACK receive window

Za MVP koristiti konfigurabilno vreme čekanja od 60 do 300 sekundi.

Početna vrednost:

```yaml
ack_window_seconds: 60
```

ACK prozor mora biti dovoljno dug da obuhvati zakazani master broadcast i eventualne individualne potvrde.

Po uspešnom prijemu potpune aplikativne potvrde, nod ne mora čekati istek celog ACK window-a.

Može odmah ugasiti radio i otići u deep sleep.

Predvideti drugu, energetski efikasniju implementaciju:

```text
Transmit report
    │
Radio sleep
    │
ESP32 deep sleep
    │
Scheduled ACK wakeup
    │
Receive ACK/config
    │
Deep sleep
```

Za ovaj režim pending report metadata mora ostati u RTC memoriji.

Ne sme doći do gubitka identiteta paketa između slanja i ACK buđenja.

Sampling i ACK događaji moraju biti koordinisani, tako da se propuštena merenja evidentiraju i ne generišu naknadno kao izmišljeni uzorci.

# 32. Duty cycle management – CRITICAL

Region:

```text
EU_868
```

Default modem preset:

```text
MEDIUM_FAST
```

Za odgovarajući EU_868 profil:

```yaml
regional_duty_cycle_limit_percent: 10
default_operational_target_percent: 5

regional_airtime_budget_per_hour_ms: 360000
operational_airtime_budget_per_hour_ms: 180000
```

Pre aktiviranja radio transmisija verifikovati regionalne parametre i važeće lokalne propise.

Ne zaobilaziti postojeći Meshtastic regional duty cycle enforcement.

Duty cycle odnosi se na ukupno TX airtime vreme, a ne na broj poruka.

Dozvoljeno je slati više paketa u kratkom vremenskom periodu ako:

- Postoji dovoljan airtime budget.
- Radio-kanal dozvoljava pristup.
- Dodeljeni transmission slot to dozvoljava.

Airtime uključuje sve transmisije:

- SENSOR_DATA.
- REPORT_MANIFEST.
- REPORT_END.
- JOIN_REQUEST.
- JOIN_ACCEPT.
- ACK_CONFIG.
- BROADCAST_ACK_CONFIG.
- TIME_SYNC.
- Retransmissions.
- Low-battery reports.
- Meshtastic-generated packets.
- Forwarded packets.

Koristiti stvarnu airtime kalkulaciju odabranog Meshtastic radio drivera.

Duty cycle istorija mora preživeti deep sleep.

Predlog:

```cpp
struct AirtimeBucket {
    uint32_t transmittedMilliseconds;
};
```

Koristiti konzervativno računanje kliznog jednokratnog vremenskog prozora od jednog sata.

Ako se koriste jednominutni bucket-i, uključiti dovoljan broj graničnih bucket-a kako se airtime ne bi potcenio.

Koristiti monotonic retained time base, ne samo UTC timestamp.

```cpp
class DutyCycleManager {
public:
    bool canTransmit(uint32_t estimatedAirtimeMs);

    void recordTransmission(uint32_t actualAirtimeMs);

    uint32_t remainingRegionalBudgetMs() const;

    uint32_t remainingOperationalBudgetMs() const;

    uint32_t nextAllowedTransmissionTime() const;
};
```

Provera mora važiti neposredno pre stvarnog radio emitovanja.

Sprečiti race condition između više queued paketa i preostalog airtime budžeta.

Ne računati istu transmisiju dva puta u različitim managerima.

Ako se RTC istorija izgubi nakon cold boot-a, primeniti konzervativan recovery period ili drugi dokazivo bezbedan mehanizam.

Ne pretpostavljati da je prethodni airtime bio nula.

Low-battery i service mode ne smeju zaobići duty cycle.

Master mora voditi sopstveni nezavisni airtime budget za ACK i ostale transmisije.

# 33. Low-battery behavior

Nivo baterije proveravati pri svakom uzorkovanju.

Default threshold:

```yaml
low_battery_threshold_percent: 10
```

Kada baterija prvi put padne ispod 10%:

```text
Trigger LOW_BATTERY_REPORT
    │
Prepare current RTC samples
    │
Check duty cycle
    │
Wake LoRa radio
    │
Send available report
    │
Wait for ACK
    │
Persist attempted unconfirmed packets
    │
Shutdown radio
    │
Enter low-battery sleep policy
```

Prinudno slanje treba da obuhvati trenutna RTC merenja.

Ako je moguće i energetski opravdano, uključiti odgovarajući deo Flash backlog-a.

Ako duty cycle ne dozvoljava slanje, zadržati podatke u postojećim skladištima.

Koristiti retained low-battery latch i hysteresis.

Ne pokretati prinudno slanje pri svakom sledećem uzorkovanju dok je baterija ispod 10%.

Ako je baterijski napon ispod bezbednog kritičnog praga, ne pokretati energetski zahtevnu radio transmisiju.

Kritični napon mora biti konfigurabilan prema konkretnoj bateriji.

Predvideti:

- Produžavanje sampling intervala.
- Produžavanje reporting intervala.
- Dublju štednju energije.
- Prekid normalnog rada do oporavka napajanja.

# 34. Network commissioning

Novi Sensor Node bez validne registracije prelazi u:

```text
UNPROVISIONED
```

Šalje:

```text
JOIN_REQUEST
```

Sadržaj:

```text
Hardware identity
Meshtastic node identity
Firmware version
Protocol version
Sensor capability bitmap
RTC sample capacity
Battery level
Join transaction identifier
```

Master:

1. Validira zahtev.
2. Proverava postojeću registraciju.
3. Registruje novi uređaj ili obnavlja postojeću registraciju.
4. Dodeljuje transmission slot.
5. Generiše konfiguraciju.
6. Šalje JOIN_ACCEPT.

JOIN_ACCEPT sadrži:

```text
Master node identity
Registered node identity
Configuration version
Sampling epoch
Sampling interval
Reporting epoch
Reporting interval
Transmission slot
ACK window
Current UTC timestamp
Join transaction identifier
```

Sensor čuva konfiguraciju i registraciju u NVS.

Neuspešan JOIN_REQUEST ponavljati uz randomized exponential backoff.

Ne ostavljati neregistrovan uređaj permanentno u RX režimu.

Automatsku registraciju dozvoliti tokom commissioning režima mastera.

Privremena nedostupnost mastera ne sme izbrisati postojeću registraciju.

# 35. Security

Koristiti privatni Meshtastic kanal.

Ne koristiti javni default channel za produkcione podatke.

Ne hardkodovati produkcione ključeve.

Ne commitovati ključeve u Git.

Sensor mora prihvatati ACK i konfiguraciju samo od autorizovanog mastera.

Sender node ID sam po sebi nije kriptografska autentifikacija.

Implementirati:

- Message authentication.
- Replay protection.
- Node identity validation.
- Report identity validation.
- Configuration version validation.

Za unicast kontrolne poruke razmotriti HMAC-SHA256 sa 16-bajtnim authentication tag-om i per-node ključevima.

Za broadcast kontrolne poruke dokumentovati security model koji omogućava proveru da poruka zaista dolazi od mastera.

Zajednički grupni HMAC ključ sam po sebi ne sprečava kompromitovan senzor da imitira mastera.

Ako je potrebna autentifikacija mastera nezavisno od drugih senzora, koristiti odgovarajući digitalni potpis ili autentifikovane per-node ACK zapise.

Uključiti authentication overhead u maksimalni payload budget.

Ne dozvoliti brisanje senzorskih podataka na osnovu neautentifikovane ili nevalidne potvrde.

# 36. Master Node responsibilities

Master predstavlja permanentno aktivan USB LoRa gateway.

Odgovornosti:

- Continuous LoRa RX.
- Node registration.
- Persistent node registry.
- Slot allocation.
- Time synchronization.
- Configuration management.
- SENSOR_DATA reception.
- Report manifest processing.
- Missing packet detection.
- Packet deduplication.
- Sample deduplication.
- Application ACK generation.
- Broadcast ACK.
- Individual ACK.
- Duty cycle management.
- USB komunikacija sa računarom.
- Diagnostic reporting.

Master ne vrši naprednu analitiku senzorskih merenja.

Master ne renderuje dashboard.

Backend, database i korisnički interfejs biće predmet budućeg projekta.

# 37. Master durable reception

Master mora potvrditi prijem samo kada:

- Paket je validiran.
- Podaci su trajno sačuvani u master journal-u ili je računar potvrdio trajno skladištenje.

Ne potvrđivati podatke koji postoje samo u volatile RAM-u ako bi resetovanje mastera izazvalo njihov gubitak.

Master treba da ima ograničeno lokalno trajno skladište.

Ako računar nije dostupan:

```text
Receive sensor data
        │
Validate and deduplicate
        │
Commit to master journal
        │
Send application ACK
```

Kada računar postane dostupan:

```text
Export pending measurements
        │
Receive host storage acknowledgement
        │
Release acknowledged master journal entries
```

Master journal nije isto što i Sensor Node failed-delivery backlog.

Ako master nema slobodnog prostora, ne slati lažno pozitivnu potvrdu.

Ograničenje Sensor Node Flash upisa ne odnosi se na trajni reception journal master uređaja.

# 38. Master node registry

```cpp
struct RegisteredNode {
    uint32_t nodeId;

    uint32_t firmwareVersion;
    uint32_t configVersion;

    uint32_t lastSeenTimestamp;
    uint32_t lastSuccessfulReportTimestamp;

    uint32_t transmissionSlotOffsetSeconds;
    uint32_t transmissionSlotDurationSeconds;

    uint16_t batteryMillivolts;
    uint8_t batteryPercentage;

    uint32_t receivedPacketCount;
    uint32_t missingPacketCount;

    uint32_t receivedSampleCount;
    uint32_t duplicateSampleCount;
};
```

Registry mora preživeti restart mastera.

Početni softverski kapacitet:

```yaml
maximum_registered_nodes: 32
```

Ovo nije garancija da 32 noda mogu koristiti bilo koji sampling/reporting interval.

Master mora validirati channel capacity i ACK airtime budget.

# 39. USB host interface

Koristiti postojeći Meshtastic Client API preko native USB Serial veze gde je moguće.

Ako su potrebna proširenja, implementirati dokumentovan strukturisani protokol.

Podržati:

```text
GET_NODES
GET_NODE_CONFIG
SET_NODE_CONFIG
SET_GLOBAL_CONFIG

SET_MASTER_TIME

ENABLE_COMMISSIONING
DISABLE_COMMISSIONING

GET_PENDING_SAMPLES
ACK_HOST_STORAGE

GET_MASTER_STATUS
GET_DUTY_CYCLE
GET_PROTOCOL_VERSION
```

Izlaz senzorskih podataka treba da uključuje:

```text
nodeId
generationId
sampleId
timestamp

capacitiveMoistureRaw
resistiveMoistureRaw
temperatureCentiDegrees

batteryMillivolts
batteryPercentage
statusFlags

RSSI
SNR
masterReceptionTimestamp
```

RSSI i SNR predstavljaju transportne metapodatke i nisu deo originalnog sensor snapshot-a.

Ne mešati debug logove i produkcione binarne USB poruke na način koji oštećuje framing.

Dozvoljeno je kreirati minimalni Python CLI unutar master projekta radi testiranja.

Ne implementirati dashboard, web aplikaciju, cloud servis ili eksternu bazu u ovoj fazi.

# 40. Project structure

Predložena struktura predstavlja dodatke postojećem Meshtastic source tree-u.

Ne uklanjati potrebne upstream direktorijume.

## Sensor Node

```text
sparklingz-sensor-node/
├── platformio.ini
├── README.md
├── AGENTS.md
├── UPSTREAM.md
├── docs/
│   ├── SPECIFICATION.md
│   ├── HARDWARE.md
│   ├── WIRING.md
│   ├── PROTOCOL.md
│   ├── STORAGE.md
│   ├── POWER_MANAGEMENT.md
│   └── TEST_PLAN.md
├── src/
│   └── modules/
│       └── sparklingz/
│           ├── common/
│           │   ├── Protocol.h
│           │   ├── ProtocolCodec.cpp
│           │   ├── MessageTypes.h
│           │   ├── SensorSample.h
│           │   ├── NodeConfiguration.h
│           │   └── PacketIdentity.h
│           └── sensor/
│               ├── SensorModule.cpp
│               ├── SensorStateMachine.cpp
│               ├── SparklingzBoardConfig.h
│               ├── SensorManager.cpp
│               ├── SensorPowerManager.cpp
│               ├── CapacitiveSensor.cpp
│               ├── ResistiveSensor.cpp
│               ├── DS18B20Sensor.cpp
│               ├── BatteryMonitor.cpp
│               ├── RTCStorage.cpp
│               ├── FlashBacklog.cpp
│               ├── ConfigurationManager.cpp
│               ├── ReportingScheduler.cpp
│               ├── TimeSync.cpp
│               ├── RadioLifecycle.cpp
│               ├── DutyCycleManager.cpp
│               └── NetworkJoinManager.cpp
└── test/
```

Ne implementirati posebnu `NailSensor` klasu koja duplira `ResistiveSensor`.

## Master Node

```text
sparklingz-master-node/
├── platformio.ini
├── README.md
├── AGENTS.md
├── UPSTREAM.md
├── docs/
│   ├── SPECIFICATION.md
│   ├── PROTOCOL.md
│   ├── USB_API.md
│   ├── NODE_MANAGEMENT.md
│   └── TEST_PLAN.md
├── src/
│   └── modules/
│       └── sparklingz/
│           ├── common/
│           └── master/
│               ├── MasterModule.cpp
│               ├── NodeRegistry.cpp
│               ├── ReportAssembler.cpp
│               ├── SampleDeduplicator.cpp
│               ├── AckManager.cpp
│               ├── ConfigurationManager.cpp
│               ├── SlotAllocator.cpp
│               ├── TimeSync.cpp
│               ├── MasterJournal.cpp
│               ├── DutyCycleManager.cpp
│               ├── NetworkJoinManager.cpp
│               └── SerialGateway.cpp
├── tools/
└── test/
```

Organizaciju prilagoditi stvarnoj arhitekturi odabranog Meshtastic commit-a.

# 41. Service mode

Implementirati servisni režim koji sprečava automatski deep sleep.

Omogućiti:

- Testiranje kapacitivnog senzora.
- Testiranje provodnog DIY senzora.
- Testiranje DS18B20.
- Prikaz sirovih ADC vrednosti.
- Prikaz izračunatog otpora zemljišta.
- Kalibraciju baterijskog ADC-a.
- Prikaz baterijskog napona i procenjenog nivoa.
- Prikaz RTC statusa.
- Prikaz Flash backlog-a.
- Prikaz duty cycle istorije.
- Ručno pokretanje report-a.
- Prikaz registracije.
- Commissioning.
- Kontrolisani factory reset.

Koristiti GPIO21 dugme ili native USB kao servisni mehanizam.

Factory reset mora biti eksplicitna operacija.

Service mode ne sme zaobići duty cycle.

# 42. Logging and diagnostics

Koristiti strukturisane log prefixes:

```text
[SPARKLINGZ][BOOT]
[SPARKLINGZ][SENSOR]
[SPARKLINGZ][RTC]
[SPARKLINGZ][FLASH]
[SPARKLINGZ][RADIO]
[SPARKLINGZ][DUTY]
[SPARKLINGZ][JOIN]
[SPARKLINGZ][ACK]
[SPARKLINGZ][CONFIG]
[SPARKLINGZ][BATTERY]
[SPARKLINGZ][SLEEP]
[SPARKLINGZ][MASTER]
```

Primer:

```text
[SPARKLINGZ][SENSOR] Sample=1042
[SPARKLINGZ][SENSOR] CapacitiveRaw=1832
[SPARKLINGZ][SENSOR] ResistiveRaw=920
[SPARKLINGZ][SENSOR] TemperatureCenti=2350
[SPARKLINGZ][BATTERY] VoltageMv=3780
[SPARKLINGZ][RTC] Samples=15 Capacity=250
[SPARKLINGZ][RADIO] WakeReason=SCHEDULED_REPORT
[SPARKLINGZ][ACK] Confirmed=4 Missing=1
[SPARKLINGZ][FLASH] AddedPackets=1
[SPARKLINGZ][SLEEP] NextWakeInSeconds=54
```

Implementirati DEBUG i PRODUCTION režime.

Production režim mora minimizovati log output, aktivno vreme procesora i korišćenje USB podsistema kada nisu potrebni.

Ne logovati ključeve ili authentication secrets.

# 43. Implementation phases

Ne implementirati kompletan projekat kao jednu monolitnu izmenu.

| Phase | Description |
|---:|---|
| 0 | Read-only initial repository analysis |
| 1 | Create independent firmware projects |
| 2 | Compile identical upstream baseline |
| 3 | Common binary protocol and unit tests |
| 4 | Board variant and GPIO conflict resolution |
| 5 | Capacitive, resistive and DS18B20 implementation |
| 6 | Battery monitor and sensor power control |
| 7 | RTC storage and sampling-only fast boot |
| 8 | Persistent duty cycle and radio lifecycle |
| 9 | SENSOR_DATA, manifest and report transmission |
| 10 | Master reception and persistent journal |
| 11 | ACK and partial ACK |
| 12 | Failed-delivery Flash backlog |
| 13 | Configuration and time synchronization |
| 14 | Network commissioning |
| 15 | Multi-node scheduling and broadcast ACK |
| 16 | Low-battery and buffer-full behavior |
| 17 | USB host communication |
| 18 | Power optimization |
| 19 | Integration and fault testing |

Regional duty cycle ograničenja moraju biti aktivna pre bilo kakvih fizičkih radio transmisija, bez obzira na fazu razvoja.

Nakon svake faze:

1. Compile relevant firmware projects.
2. Execute available automated tests.
3. Resolve compilation errors.
4. Update documentation.
5. Record completed requirements.
6. Record unresolved limitations.
7. Verify original directory integrity.
8. Verify common protocol compatibility.

# 44. Mandatory acceptance tests

| ID | Test | Expected result |
|---|---|---|
| T01 | Original directory integrity | No changes |
| T02 | Independent firmware builds | Both compile |
| T03 | Capacitive ADC | Valid filtered reading |
| T04 | DIY resistive sensor | Valid ADC reading, excitation disabled afterward |
| T05 | DS18B20 | Valid temperature and CRC handling |
| T06 | Battery ADC | Calibrated voltage reading |
| T07 | Sensor power shutdown | Sensors unpowered during sleep |
| T08 | Sampling-only boot | No LoRa RX/TX or unnecessary radio initialization |
| T09 | RTC persistence | Samples survive multiple deep sleeps |
| T10 | Successful report | RTC data cleared, zero sensor data Flash writes |
| T11 | Partial ACK | Only missing attempted packets written to Flash |
| T12 | ACK timeout | All attempted unconfirmed packets written to Flash |
| T13 | Backlog retransmission | Old eligible packets retransmitted |
| T14 | Duplicate packet | No duplicate master samples |
| T15 | Retention | Data older than 24 h is not retransmitted |
| T16 | Broadcast ACK | Only explicitly confirmed data removed |
| T17 | Broadcast omission | Sensor retains unconfirmed data |
| T18 | Configuration update | Valid config applied and persisted |
| T19 | Duty cycle persistence | Airtime survives deep sleep |
| T20 | Duty cycle exhaustion | No illegal transmission |
| T21 | Low battery | Forced report triggered once per threshold crossing |
| T22 | New sensor registration | Valid configuration received |
| T23 | Master unavailable | Sampling continues, failed deliveries retained |
| T24 | Invalid ACK | No unrelated data deleted |
| T25 | Interrupted Flash write | Safe recovery |
| T26 | Unsent RTC data | Remains in RTC, never spilled to Flash |
| T27 | Host disconnect | Master preserves acknowledged data |
| T28 | Time synchronization | Nodes follow common epochs |
| T29 | Buffer full | Forced report or bounded sampling suspension |
| T30 | GPIO ownership | No competing subsystem initialization |
| T31 | Radio shutdown | SX1262 remains asleep during sampling cycles |
| T32 | Parasitic powering | No sensor powering through signal lines |
| T33 | Authentication failure | Control message rejected |
| T34 | Multi-node reports | Scheduled slots and valid ACK behavior |
| T35 | Common protocol | Identical wire-format golden test vectors |
| T36 | Cold boot | Valid generation ID and safe airtime recovery |

Dodatno testirati:

- Truncated packets.
- Malformed sample counts.
- Unsupported protocol versions.
- Duplicate ACKs.
- Old generation ACKs.
- Replay attacks.
- Interrupted configuration writes.
- RTC corruption.
- Clock corrections.
- Report manifest loss.
- REPORT_END loss.
- Individual sensor failures.
- ADC saturation.
- Flash full.
- Master journal full.

# 45. Power optimization requirements

Prioriteti:

1. Izbegavati kompletan Meshtastic boot tokom sampling-only ciklusa.
2. Držati SX1262 u sleep režimu između komunikacionih događaja.
3. Napajati senzore samo tokom uzorkovanja.
4. Skratiti DS18B20 conversion time uz prihvatljivu rezoluciju.
5. Minimizovati CPU active time.
6. Minimizovati log output.
7. Isključiti Wi-Fi, Bluetooth i nepotrebne periferije.
8. Izbegavati redovne Flash upise senzorskih podataka.
9. Minimizovati ACK RX window.
10. Ugasiti statusnu LED tokom normalnog rada.
11. Izbegavati nepotrebne Meshtastic sistemske poruke.
12. Minimizovati retransmisije kroz deduplikaciju i scheduling.

Na fizičkom hardveru izmeriti:

```text
Cold boot current
Sampling-only active current
Sensor stabilization current
Deep sleep current
SX1262 sleep current contribution
Radio TX current
Radio RX current
Flash write current
Complete sampling cycle energy
Complete reporting cycle energy
```

Ne procenjivati autonomiju samo iz deklarisane deep sleep potrošnje ESP32 čipa.

Uključiti potrošnju cele pločice, radio modula, regulatora, razdelnika baterije i senzora.

# 46. Default configuration

```yaml
sparklingz:
  protocol_version: 1

  radio:
    region: EU_868
    modem_preset: MEDIUM_FAST
    application_port: 256
    application_payload_limit_bytes: 200
    regional_duty_cycle_percent: 10
    operational_duty_cycle_percent: 5

  sampling:
    interval_seconds: 60
    minimum_interval_seconds: 10
    adc_resolution_bits: 12
    ds18b20_resolution_bits: 10

  reporting:
    interval_seconds: 900
    ack_window_seconds: 60
    maximum_ack_window_seconds: 300
    retransmit_at_next_report: true
    prioritize_new_measurements: true

  storage:
    rtc_budget_bytes: 6144
    rtc_buffer_full_threshold_percent: 95
    flash_retention_seconds: 86400
    flash_failed_delivery_only: true

  battery:
    low_threshold_percent: 10
    divider_multiplier: 4.030303
    maximum_voltage_mv: 4200

  resistive_sensor:
    reference_resistance_ohms: 10000
    electrode_spacing_mm: 25
    electrode_inserted_length_mm: 50
    polarity_reversal_enabled: false

  master:
    maximum_registered_nodes: 32
    durable_ack_required: true

  peripherals:
    wifi_enabled: false
    bluetooth_enabled: false
    gps_enabled: false
    oled_enabled: false
    standard_telemetry_enabled: false
    production_led_enabled: false
```

Ove vrednosti predstavljaju inicijalne konfigurabilne parametre.

Stvarni maksimalni broj uzoraka, airtime i kapacitet mreže izračunavati na osnovu implementacije i konfiguracije.

# 47. Documentation deliverables

Oba projekta moraju imati:

```text
README.md
AGENTS.md
UPSTREAM.md

docs/SPECIFICATION.md
docs/PROTOCOL.md
docs/TEST_PLAN.md
```

Sensor projekat dodatno:

```text
docs/HARDWARE.md
docs/WIRING.md
docs/STORAGE.md
docs/POWER_MANAGEMENT.md
```

Master projekat dodatno:

```text
docs/USB_API.md
docs/NODE_MANAGEMENT.md
```

README mora sadržati:

- Dependency installation.
- Build commands.
- Flash commands.
- Hardware configuration.
- Wiring.
- Serial monitoring.
- Commissioning.
- Basic testing.
- Known limitations.

UPSTREAM.md mora sadržati:

- Meshtastic upstream repository.
- Exact commit SHA.
- Release version.
- Modified upstream files.
- Reason for every core modification.

AGENTS.md mora sadržati glavne arhitektonske invarijante i zabrane.

U PROTOCOL.md dokumentovati kompletne binarne formate, endianness, validne dužine, fragmentaciju, authentication overhead, retransmission behavior i golden test vectors.

# 48. Execution instructions

Započni read-only analizom inicijalnog direktorijuma.

Kreiraj dva nova nezavisna firmware projekta.

Pinuj identičan Meshtastic upstream commit.

Analiziraj stvarni Meshtastic source code pre implementacije.

Ne izmišljaj API-je, klase ili metode koje ne postoje u izabranoj verziji.

Prvo uspešno kompajliraj baseline firmware za oba uređaja.

Zatim implementiraj funkcionalnosti prema definisanim fazama.

Nemoj samo generisati skeleton klase, prazne metode ili TODO komentare i predstaviti ih kao završenu implementaciju.

Ako fizički hardver nije dostupan, implementiraj odgovarajuće mock i native unit testove.

Jasno razlikuj:

```text
Implemented
Compiled
Unit tested
Integration tested
Hardware verified
Not verified
```

Ne tvrdi da je nešto hardverski verifikovano ako je samo kompajlirano.

Ne pokreći destruktivno brisanje ili formatiranje bez eksplicitne potrebe.

Ne menjaj inicijalni direktorijum.

Konačni rezultat treba da budu dva funkcionalno nezavisna, međusobno kompatibilna firmware projekta, spremna za build, flash i fizičko testiranje.

# 49. Non-negotiable architectural invariants

```text
ORIGINAL DIRECTORY = STRICTLY READ ONLY

NUMBER OF NEW PROJECTS = 2

PHYSICAL SENSORS = 3

CAPACITIVE MOISTURE SENSOR = GPIO1

DIY RESISTIVE MOISTURE SENSOR = GPIO5 + GPIO6

DS18B20 TEMPERATURE SENSOR = GPIO43

BATTERY ADC = GPIO4

SENSOR POWER CONTROL = GPIO44

GPIO2 = RESERVED

GPIO3 = RESERVED STRAPPING PIN

SAMPLING DATA = RTC RAM ONLY

SENSOR FLASH = ATTEMPTED BUT UNCONFIRMED DELIVERY ONLY

UNSENT DATA = RTC RAM

SUCCESSFUL NORMAL OPERATION =
ZERO SENSOR MEASUREMENT FLASH WRITES

SAMPLING-ONLY WAKEUP = NO RADIO RX/TX

RADIO ACTIVE =
REPORTING / ACK / JOIN / REQUIRED SERVICE ONLY

SENSOR POWER ACTIVE = SAMPLING ONLY

DATA DELETION =
EXPLICIT VALID APPLICATION ACK
OR DOCUMENTED RETENTION EXPIRATION

FAILED DELIVERY RETENTION = MAXIMUM 24 HOURS

DUTY CYCLE = ALWAYS ENFORCED

DUTY CYCLE HISTORY = RETAINED ACROSS DEEP SLEEP

MASTER = ALWAYS-ON USB LORA GATEWAY

MASTER ACK = DURABLE DATA ACCEPTANCE

SENSOR = MAXIMUM BATTERY AUTONOMY
```