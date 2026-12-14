# Sparklingz pregled preko običnog Meshtastic čvora

[English installation, build, pairing and operating guide](../USER_GUIDE.md)

Senzor XIAO ESP32-S3 + Wio-SX1262 šalje direktnu tekstualnu poruku na privatnom primarnom kanalu Sparklingz. Prijemnik ostaje na originalnom Meshtastic firmware-u. Koristi samo tamo gde je EU_868 dozvoljen. Obe ploče moraju imati odgovarajuće antene. Ploče isključi pre montaže.

## Dashboard za celu mrežu

Na Linuxu instaliraj python3-tk i u aktiviranom virtuelnom okruženju iz foldera `monitor` pokreni

```bash
python -m pip install -r requirements-dashboard.txt
python dashboard.py --demo
```

Dashboard automatski traži raspakovane GeoTIFF slojeve u `soil-data/` u korenu projekta, zatim u `monitor/soil-data/` i u radnom direktorijumu. Opcija `--soil-dir` ima prednost. Terminal ispisuje pronađenu putanju. Posle dodavanja rastera ponovo pokreni dashboard.

Demo koristi tri simulirana noda i zasebnu bazu u memoriji. Kada nađe rastere, koristi ih i u demo prikazu. Ako lokacija nije pokrivena, pomeri pin na pokriveno područje. Samo demo bez rastera koristi izmišljeno zemljište. Za prijem zatvori demo, stari GUI i sve što koristi isti port. Upari svaki senzor sa istim masterom preko `veza.py upari` po uputstvu ispod. Već uparene uređaje ne moraš ponovo podešavati. Priključi master i izaberi jednu komandu.

```bash
python dashboard.py --port /dev/ttyACM0
python dashboard.py --port /dev/ttyACM0 --soil-dir "/putanja/do/raspakovanih/podataka"
```

Poslednji upareni ID se vidi odmah. Ostali nodovi se dodaju po prijemu ispravne poruke SZ-SENZOR-01 na primarnom kanalu. ID je Meshtastic adresa pošiljaoca. Svako sa ključem može poslati takvu poruku. Istorija i postavke se čuvaju lokalno u `~/.config/sparklingz/network-*.sqlite3` odvojeno po ključu. Bez prijema nema novih merenja. Tačan trenutak uzorkovanja nedostaje u paketu. Vreme poslednjeg uzorka procenjujemo iz rxTime ili sata računara, prethodne unazad po periodi. Promena periode u GUI utiče samo na buduće pakete, firmware i dalje koristi 10 s i šalje na 60 s.

1. Izaberi red, upiši GPS ili klikni na mapu, unesi dubinu 0–200 cm i sačuvaj. OpenStreetMap zahteva internet i dobija zahteve za pločice prikazanog područja. Bez interneta koristi ručni unos. Prosek uz pin obuhvata konačne pritiske u poslednjih 60 minuta bez obzira na trajanje grafikona.
2. Grafik 1/CAP prikazuje recipročnu vrednost sirovog ADC očitavanja. Nula i greška CAP daju prekid. Bez priključenih sondi ADC može plutati. Ostavi kalibraciju praznu tokom testa veze.
3. Za pritisak unesi dve izmerene vrednosti CAP i odgovarajuće poznate zapreminske vlage u procentima, kao i standardnu devijaciju vlage u procentnim poenima (2 znači 0,02 m³/m³). Program linearno interpolira vlagu po 1/CAP samo između unetih tačaka. Ovo je jednostavna kalibracija po sondi. Za regresiju sa otporom i temperaturom potrebni su referentni uzorci. Promena lokacije, dubine ili kalibracije ponovo računa i staru istoriju istog ID-a.
4. Za `--soil-dir` izaberi koren EU-SoilHydroGrids sa MRC, FC i WP GeoTIFF slojevima. Vidi nazive i redosled kanala u `soil_hydraulics.py`. Proveri faktore pre korišćenja stvarnih podataka. Klasa pretpostavlja 0,0001 za MRC i 0,01 za FC/WP. Za prikaz FC i WP dovoljni su pokrivena lokacija i dubina. Za krivu pritiska potrebna su i kalibrisana očitavanja i σ.
5. Proračun uvek koristi `interpolate=True`. Linije FC i WP su pritisci na istoj van Genuchten krivoj. Osenčeni opseg je transformacija vlage ±1σ, bez greške samih mapa. Neograničeni pritisci se izostavljaju sa grafika i iz proseka.

## Linux

Iz korena repozitorijuma na grani main pokreni

```bash
cd monitor
sudo apt install python3-venv python3-tk
python3 -m venv ~/sz-monitor
source ~/sz-monitor/bin/activate
python -m pip install -r requirements.txt 'esptool>=5,<6'
python gui.py --demo
```

Zatvori demo. U nastavku priključuj po jednu ploču. Posle svake promene proveri port pomoću `python -m serial.tools.list_ports -v`. Zatvori drugi monitor, Web Flasher i Meshtastic CLI. Ako Linux javlja error -71 i ne dobiješ port, najpre treba rešiti USB vezu.

### 1. Ažuriraj samo senzorsku ploču

Ovaj fajl je za postojeći Sparklingz senzor sa aktivnim app0 na 0x10000. Za praznu ploču potrebna je kompletna instalacija. Drži B na XIAO dok priključuješ kabl, zatim otpusti. Ne briši fleš.

```bash
sha256sum -c SHA256SUMS
python -m esptool --chip esp32s3 --port /dev/ttyACM0 --baud 460800 write-flash 0x10000 sparklingz-sensor.app.bin
```

Posle upisa priključi samo senzor bez držanja BOOT i sačekaj deset sekundi. Zatvori serijski monitor. Iz direktorijuma monitor pokreni `python ../usb-test/provera.py sensor --port /dev/ttyACM0`. Očekuj `OK sensor`. Ako vidiš ponovljene restartove i ELF `74759841fd9703fa`, još radi prethodna verzija sa greškom pri pokretanju konzole.

Odspoji senzor. Sačuvaj postojeća podešavanja prijemnika ako ih želiš kasnije vratiti.

### 2. Priključi samo običan Meshtastic master

```bash
python veza.py podesavanje /dev/ttyACM0
```

Potvrda DA menja primarni kanal 0 i LoRa profil na EU_868 / MEDIUM_FAST, automatski izbor frekvencijskog slota, bez MQTT prosleđivanja na tom kanalu. Podrazumeva namenski prijemnik. Ako već postoji kanal Sparklingz sa 32-bajtnim ključem, zadržava taj ključ. Inače generiše slučajan ključ. Posle restarta proveri port i ostavi master priključen za početak narednog koraka.

Ako region i modem_preset ostanu 0, pokreni `python veza.py radio /dev/ttyACM0`. Komanda radi i bez Sparklingz kanala. Proverava samo radio posle ponovnog povezivanja. Zatim ponovi podesavanje kako bi proverio ili postavio kanal i ključ pre uparivanja.

### 3. Upari

Za proveru bez upisa pokreni `python veza.py provera /dev/ttyACM0`. Prikazuju se postavke i dužina ključa. Posle podešavanja skripta ponovo otvara port i proverava upis.

```bash
python veza.py upari /dev/ttyACM0
```

Skripta učitava stvarne postavke mastera. Tek kad ispiše zahtev za port senzora, odspoji master i priključi senzor bez držanja BOOT. Sačekaj deset sekundi i potvrdi port. Skripta proverava ID preko !STATUS i šalje ključ lokalno komandom !MONITOR. Koristi pouzdan računar. Ne objavljuj ključ. U ~/.config/sparklingz/monitor.json čuvaju se samo ime, ID i otisak ključa. Za zamenu senzora ponovi uparivanje.

### 4. Pokreni prijem


Posle uparivanja resetuj senzor bez držanja dugmadi. Za autonomni rad koristi USB punjač bez podataka. Za testiranje možeš ostaviti upareni senzor na računaru. Tada ostaje budan i šalje dok pratiš serijski ispis. Merenje baterije ostaje isključeno. Priključi i master, proveri oba porta sa `python -m serial.tools.list_ports -v` i prilagodi brojeve u komandama. Otvori poseban terminal za svaki uređaj.

Ako je senzor na ACM1, pokreni `python -m serial.tools.miniterm /dev/ttyACM1 115200 --eol LF --echo`. Komanda `!STATUS` ostaje dostupna. Izlaz je Ctrl+]. Tumačenje poruka

- `[USB] service only` znači da automatska predaja miruje. Ako je `monitor=0`, proveri uparivanje i resetuj posle prenosa ključa. Ako je `forced=1`, proveri korisničko dugme i NVS log.
- `[SAMPLE]` pokazuje ADC, temperaturu u stotinkama stepena i preostalu blokadu u sekundama (`lock_s`). Bez sondi vrednosti nisu pouzdane. Kada je postavljen bit 4, zanemari temperaturu.
- `[TX] queued` znači da je poruka predata redu za slanje. `radio complete` potvrđuje lokalni završetak predaje. Prijem proveri u GUI-ju. `timeout` i `blocked or failed` znače da nema potvrde završetka.

Za master na ACM0 pokreni

```bash
python gui.py --port /dev/ttyACM0
```

U režimu MONITOR senzor uzorkuje na 10 s. Prvi izveštaj je zakazan 60 s od početka rada, posle šest merenja, a naredni na svakih 60 s. Inicijalizacija USB-a i radija može dodati nekoliko sekundi. Posle restarta ponovo se čeka samo jedan minut. Važi ograničenje od jedne tekstualne predaje po ciklusu do 2 s uz postojeću proveru ukupnog vremena predaje. GUI uživo čuva poslednjih 500 primljenih poruka u memoriji. Klik na poruku prikazuje uzorke po redosledu. Vreme je lokalno vreme prijema na računaru. Ako se USB prekine, ponovo pokreni GUI.

Primer skraćene poruke je `SZ-SENZOR-01 #3 2030,1280,2310,40`. Redom se prenose dva sirova ADC očitavanja, temperatura u stotinkama °C i zastavice. Bitovi 1, 2 i 4 označavaju neispravna očitavanja pojedinačnih senzora, 8 nedostupnu bateriju i 32 nesinhronizovan sat. Nepovezani analogni ulazi mogu pokazivati nasumične vrednosti.

Ime je oznaka u poruci. U Meshtastic listi čvorova može se videti samo ID. GUI proverava kanal, ID pošiljaoca, oznaku i format. Filter nije kriptografski dokaz identiteta. Svako ko ima ključ kanala može čitati poruke. Režim uživo nema Sparklingz ACK, arhiviranje ni naknadnu isporuku propuštenih merenja. Ponovni uspešan !PROVISION za namenski Sparklingz master isključuje ovaj režim nakon restarta. U tom protokolu ranije sačuvane konfiguracije ostaju na snazi. Podrazumevani intervali za nove konfiguracije su 10/60 s i uz slot od 25 s staju dva podrazumevana slota u minut.

## Testovi

`python -m unittest -v` proverava podešavanje, uparivanje, filter i dekodiranje Meshtastic paketa bez fizičkog radija. `python test_firmware.py` koristi g++ i libssl-dev za simulaciju uzorkovanja i formiranja poruka.

### Provera sa podacima iz repozitorijuma

`python dashboard.py --demo` koristi stvarne parametre zemljišta iz 20 područja i simulirane uzorke. Za prvu lokaciju (44.808, 20.440, 15 cm) probni unos vlage 30 ± 1 procentni poen daje −46,35 kPa, interval od −55,68 do −38,71 kPa, FC −32,40 kPa i WP −1071,08 kPa. Proveri pomoću `python -m unittest test_dashboard.DashboardTests.test_repository_soil`.

Kad je apsolutni WP preko deset puta veći od apsolutnog FC (uz prag od 1 kPa), osa pritiska koristi simetričnu logaritamsku skalu sa linearnim delom oko nule do ±10 kPa. Vrednosti i satni prosek ostaju u kPa.
