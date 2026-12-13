# Sparklingz USB test za XIAO ESP32-S3 + Wio SX1262

Probna izmena na osnovu v1.3.1. Izmene su uključene u granu sparklingz-v1.3. Za ovu probu koristi fajlove iz direktorijuma usb-test. Direktorijumi release sadrže prethodnu verziju. Obe aplikacije koriste TinyUSB CDC. Posle restarta proveri aktuelni port sa `python -m serial.tools.list_ports -v`. Razdelnik je i dalje deaktiviran.

Samo za već instalirani Sparklingz sa aktivnim app0 na 0x10000. Zatvori monitor i priključi jednu ploču. Drži BOOT dok priključuješ kabl, zatim pusti BOOT. Proveri port i po potrebi promeni ttyACM0. Izaberi samo odgovarajući fajl za tu ploču.

```bash
source ~/sparklingz-env/bin/activate
sha256sum -c SHA256SUMS
python -m serial.tools.list_ports -v
python -m esptool --chip esp32s3 --port /dev/ttyACM0 --baud 460800 write_flash 0x10000 sparklingz-master.app.bin
```

Za senzor zameni sparklingz-master.app.bin sa sparklingz-sensor.app.bin. Ne briši fleš.
Isključi ploču, priključi bez BOOT i sačekaj deset sekundi. Pokreni odgovarajuću proveru.

```bash
python provera.py master --port /dev/ttyACM0
python provera.py sensor --port /dev/ttyACM0
```

Očekuje se OK za priključenu ulogu. Provera šalje samo upit o verziji ili statusu. Monitor se ponovo otvara posle svakog priključenja.

Senzor pri resetu čeka do 8 s na USB host. Upareni senzor u režimu MONITOR ostaje budan i šalje uz aktivan USB host. Prisilni servisni režim pauzira predaju. Za autonomni rad pokreni ga preko USB punjača bez podataka. Za servis koristi pouzdan računar jer port prihvata komande za konfiguraciju. Buđenje tajmerom preskače ovu proveru. Ako je senzor već uspavan na drugom napajanju, poveži ga sa računarom i pritisni RESET.
