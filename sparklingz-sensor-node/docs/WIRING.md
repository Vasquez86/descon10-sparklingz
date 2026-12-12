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
