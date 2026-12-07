# Neiti Aika

Itsenäinen Raspberry Pi -pohjainen puhuva kello, jossa vanha puhelinluuri,
Google AIY Voice HAT V1 ja Stream Deck muodostavat fyysisen käyttöliittymän.
Laite kertoo kellonajan, päivämäärän ja sään sekä soittaa valittavan
automaattisen tasatuntimerkin omasta 3,5 mm:n äänilähdöstään.

## Lähdekoodi ja paikalliset tiedostot

```sh
git clone https://github.com/Bambi8000/neitiaika.git
cd neitiaika
python3 neitiaika.py --dry-run
python3 -m unittest discover -s tests -q
```

Repositorio sisältää lähdekoodin, testit, asennusohjelmat ja suunnittelumuistiot.
Paikalliset puhekirjastot, asetukset, välimuistit, SSH-avaimet ja varmuuskopiot
ovat versionhallinnan ulkopuolisessa `.local/`-kansiossa. Noora-katkelmat luodaan
itse komennolla `scripts/prepare-noora-clock.py` alempana olevan ohjeen mukaan.
RETRO toimii paikallisella eSpeak NG:llä; englanninkielisen robotin voi valita näin:

```sh
mkdir -p .local
printf '%s\n' '{"preset":"robot-en"}' > .local/retro-settings.json
```

Alla olevat asennusohjelmat ja systemd-palvelu olettavat Pi:lle käyttäjän `neitiaika`
ja projektin sijainniksi `/home/neitiaika/neitiaika`. Muulla käyttäjällä polut ja
palvelun käyttäjä pitää sovittaa ennen asennusta. Laiteasennus alkaa kohdasta
[Valmistele Raspberry Pi](#1-valmistele-raspberry-pi).

## Tilanne 7.12.2026

- Projektikuvaus on tallessa tiedostossa `docs/project-handoff-v0.1.txt`.
- Raspberry Pi 3 Model B Plus Rev 1.3: Debian 13 (trixie), 64-bit,
  kernel `6.18.65+rpt-rpi-v8`, Python 3.13.5. Juuriosiolla 25 GB vapaata.
- SSH ja Wi-Fi-yhteyden automaattinen yhdistäminen on varmistettu.
- Aikavyöhyke `Europe/Helsinki`, NTP aktiivinen ja järjestelmäkello synkronoitu.
- Stream Deck Original (`0fd9:0060`, 15 painiketta) toimii suoraan Pi:llä oman
  ohjauksen kautta. Kaikki painikekuvat, asetukset ja äänet ovat Pi:n levyllä.
  Käyttö ei tarvitse Macia, Companionia tai Elgaton työpöytäohjelmaa.
- Ohjelma muodostaa kellonajan suomeksi. Palvelun ääneksi on valittu Noora
  (`fi-FI-NooraNeural`), jota käytetään kokonaan paikallisena 217 katkelman kirjastona
  (`--voice noora-local`). Myös varaääni eSpeak NG on paikallinen.
  Käyttäjä vahvisti, että puhe alkaa heti ja katkelmien rytmi kuulostaa hyvältä.
- Sekunnit ja ajoitettu aikamerkkitila on lisätty ja kokeiltu Pi:n kaiuttimella.
  Stream Deck valitsee puhetilan ja fyysinen painike laukaisee sen. Oletustila
  on SEKUNNIT, mutta viimeksi valittu tila palautuu käynnistyksessä.
  Käyttäjä on vahvistanut painikkeella sekä sekuntien että aikamerkin kuulumisen.
  Palvelun loki vahvistaa merkin toiston eikä palvelu ole kaatunut.
- Voice HAT V1 on otettu käyttöön ja lyhyt suomenkielinen puhetesti kuului käyttäjän
  vahvistuksen mukaan kaiuttimesta. eSpeak NG 1.52.0 on asennettu.
- Äänikortin pysyvä ALSA-tunnus on `sndrpigooglevoi` (uudelleenkäynnistyksessä numero vaihtui 2:sta 1:een).
  Ohjelma käyttää suoraan laitetta `plughw:CARD=sndrpigooglevoi,DEV=0`.
- MVP:n ensimmäinen onnistumiskriteeri on vahvistettu: Voice HATin painiketta
  painamalla kaiutin kertoo oikean kellonajan suomeksi. Testi vahvistettiin
  sekä ohjelman lokista että käyttäjän kuuntelulla.
- Automaattikäynnistys on asennettu: `neitiaika.service` on `enabled` ja
  `active (running)`, ja lokin mukaan painikekuuntelu on valmis. Palvelu toimii
  tavallisena `neitiaika`-käyttäjänä; havaittuja uudelleenkäynnistyksiä tai
  käynnistysvirheitä ei ole (`NRestarts=0`, `ExecMainStatus=0`).
  Pi käynnistettiin uudelleen 6.12.2026: kellopalvelu, Voice HAT ja Stream Deck
  käynnistyivät itsenäisesti. Käynnistystunnus vaihtui ja palvelu oli heti
  `enabled`/`active`. NTP-synkronointi vahvistettiin käynnistyksen jälkeen.
- HTTP API ja muut puhetilat tulevat myöhemmin. Stream Deckin itsenäinen käyttö
  ei tarvitse HTTP-palvelua tai ulkoista tietokonetta.

## Stream Deck: itsenäinen 15 painikkeen sivu

| | | | | |
|---|---|---|---|---|
| AIKA | SEKUNNIT | ON/OFF | MERKKI | SÄÄ |
| HELSINKI | LONTOO | SHANGHAI | SOUL | SAN FRANCISCO |
| Neiti | RETRO | ÄÄNI − | ÄÄNI + | PÄIVÄMÄÄRÄ |

Puhetilapainikkeet ovat valitsimia. Niistä ei käynnisty puhetta. Valittu tila
näkyy korostettuna myös silloin, kun toisto ei ole käynnissä.

1. Valitse AIKA, SEKUNNIT, SÄÄ tai PÄIVÄMÄÄRÄ.
2. Valitse halutessasi aikavyöhyke, ääni ja voimakkuus.
3. Käynnistä valittu toiminto fyysisestä painikkeesta.

- **AIKA** kertoo laukaisuhetken tunnit ja minuutit. **SEKUNNIT** kertoo lyhyesti tulevan
  ajan sekunteineen (”Äänimerkillä kello on…”). Sen lopun merkki osoittaa juuri
  lausutun ajan. Kohde valitaan kokonaisen sekunnin tarkkuudella tavallisesti
  noin 8–9 sekunnin päähän; tämä ei ole painallushetken ajan tallenne.
- **ON/OFF** kytkee valitun automaattisen tuntimerkin päälle tai pois.
  Se ei vaihda luurin puhetilaa eikä käynnistä puhetta tai testimerkkiä painalluksesta.
  Pips käyttää Pi:n 3,5 mm:n lähtöä, puhe edelleen Voice HATia.
- **MERKKI** korvaa JATKUVA 20 S -painikkeen. Jokainen painallus valitsee seuraavan
  aikamerkin järjestyksessä BBC/Yle → Japani → WWV → Westminster → Neiti → Kiina
  → BBC/Yle. Painike näyttää valitun merkin. Valinta on hiljainen ja säilyttää
  ON/OFF-tilan sekä luurin puhetilan. Myös minkä tahansa puhetilan valinta pysäyttää
  käynnissä olevan puheen ja odottavan luurin aikamerkin.
- Kaupunkipainikkeet valitsevat seuraavien ilmoitusten aikavyöhykkeen. Valittu
  kaupunki on korostettu. Myös päivämäärä luetaan valitulta aikavyöhykkeeltä.
- **Neiti** valitsee paikalliset suomenkieliset Noora-katkelmat. **RETRO** valitsee
  käyttäjän kuuntelukokeessa hyväksymän englanninkielisen robottiäänen.
- Äänenvoimakkuutta muutetaan kahden yksikön askelin välillä 0–60. Luku näkyy
  molemmissa voimakkuuspainikkeissa. Uusi voimakkuus ja ääni koskevat seuraavaa ilmoitusta.
  Yläraja nostettiin 30:stä 60:een luurin kuuntelukoetta varten. Päivitys ei muuta
  tallennettua voimakkuutta. Lukema on ohjelman amplitudiasetus, ei äänenpainetaso.
- **PÄIVÄMÄÄRÄ** korvaa aiemman OLETUS-painikkeen. Se valitsee päivämäärätilan,
  joka kertoo laukaisusta viikonpäivän, päivän, kuukauden ja vuoden.
- **SÄÄ** korvaa STOP-painikkeen. Se valitsee hiljaisesti säätilan;
  luurin PTT lukee valitun kaupungin lämpötilan, säätilan ja tuulen.

Laukaisu käyttää BCM GPIO 23:a, joka yhdistetään painalluksella maahan.
Voice HATin testipainike ja luurin muutettu PTT käyttävät samaa ohjelmistotoimintoa.
Tilaa vaihdettaessa käynnissä oleva toisto ja jatkuva jakso
pysähtyvät; uusi toiminto odottaa seuraavaa fyysistä laukaisua.
Vanha tallennettu JATKUVA- tai AIKAMERKKI-puhetila siirtyy SEKUNNIT-tilaan.

Valittu tila (`selected_mode`), ääni, aikavyöhyke ja voimakkuus tallennetaan
atomisesti `.local/control-settings.json`-tiedostoon. Kaikilla toiminnoilla on
yhteinen toistojono, joten puhetta tai aikamerkkejä ei soiteta päällekkäin.
USB:n irrotus ei pysäytä kellopalvelua; Stream Deckiä etsitään uudelleen automaattisesti.

Ohjaus käyttää `streamdeck==0.10.0`- ja `pillow==13.0.0`-kirjastoja erillisessä
`.venv-control`-ympäristössä. Se jakaa Pi:n järjestelmän GPIO-kirjastot. Vain
Stream Deckin USB-oikeus ja palvelun asennus tarvitsevat ylläpito-oikeuksia.

```sh
python3 -m venv --system-site-packages .venv-control
.venv-control/bin/python -m pip install -r requirements-control.txt
sudo bash scripts/setup-streamdeck.sh
```

Asennus lisää `libhidapi-libusb0`- ja `fonts-dejavu-core`-paketit, tälle Stream Deck
Original -mallille rajatun USB-säännön `/etc/udev/rules.d/99-neitiaika-streamdeck.rules`
sekä päivittää `neitiaika.service`-palvelun. Palvelu suoritetaan `neitiaika`-käyttäjänä
ryhmillä audio, gpio ja plugdev. Käynnistys käyttää vain Pi:n polkuja:

```sh
/home/neitiaika/neitiaika/.venv-control/bin/python -u /home/neitiaika/neitiaika/neitiaika.py --button --streamdeck --volume 10 --voice noora-local --signal
```

Painikesivun esikatselu on `.local/streamdeck-preview.png`. USB-ohjauksen lähde:
[python-elgato-streamdeck](https://github.com/abcminiuser/python-elgato-streamdeck).
Elgaton [oma ohjelma tukee Windowsia ja macOS:ää](https://www.elgato.com/us/en/p/stream-deck).
Itsenäiseen Pi-käyttöön valittiin suora USB-ohjaus.

Ohjelmistotesteissä (69 kpl) tarkistetaan toiston sarjoitus, uuden pyynnön tekemä peruutus, pysäytys ja
jatkuva tila, asetusten säilyminen sekä äänenvoimakkuuden rajat.
Pi:n loki vahvistaa Stream Deck Originalin avautumisen ja sivun latautumisen.
Käyttäjä kokeili aikavyöhykkeitä, äänen valintaa ja jatkuvan tilan pysäytystä.
SEKUNNIT-painikkeen alkuperäinen painallushetken aika muutettiin palautteen
perusteella tulevan merkin ajaksi. Uudelleenkäynnistyksen jälkeinen painallus
23.47.05 ilmoitti ajan 23.47.14, ja toisto vahvisti merkin kohdistuksen siihen.
Palvelun uudelleenkäynnistystestissä ei tullut kaatumisia (`NRestarts=0`).

Tilavalitsimet ja päivämäärä otettiin käyttöön 7.12.2026 käyttäjän
käynnistettyä palvelun uudelleen. Käyttäjä vahvisti, että PÄIVÄMÄÄRÄ-valinta
on hiljainen ja vasta HATin testipainike kertoo päivämäärän.

## Valittava automaattinen tasatuntimerkki

Ylärivin kolmas painike näyttää pelkän ON- tai OFF-tilan. Neljäs painike valitsee
merkin ja näyttää sen nimen. Molemmat asetukset säilyvät uudelleenkäynnistyksessä.
Vanha JATKUVA 20 S -toiminto poistui painikesivulta.

| Valinta | Kuultava rakenne | Ajan oikea hetki |
|---|---|---|
| BBC/Yle | Viisi lyhyttä ja yksi pitkä 1000 Hz:n merkki | Pitkän merkin alku |
| Japani | Kolme matalaa 440 Hz:n merkkiä ja sammuva 880 Hz:n loppuääni | Korkeamman äänen alku |
| WWV | Lyhyet 1000 Hz:n napsahdukset, tauko, 800 ms:n 1500 Hz:n loppuääni | Loppuäänen alku |
| Westminster | Lyhyt oma nelisävelinen kellosovitus ja matala lyönti | Matalan lyönnin alku |
| Neiti | Oma pehmeä kaksisävelinen merkki | Toisen äänen alku |
| Kiina | Viisi matalaa 800 Hz:n merkkiä ja korkeampi 1600 Hz:n loppuääni | Korkeamman äänen alku |

Kaikki merkit muodostetaan paikallisesti matematiikalla. Japani ja Westminster
ovat aiempien kuunteluesimerkkien havainnollistavat sovitukset, Westminster ei
ole Big Ben -äänite tai sen koko tasatuntimelodia. Neiti on projektin oma merkki.
Kiinan merkin ensimmäiset äänet kestävät tässä 250 ms ja loppuääni 500 ms;
tämä toteuttaa kuultavan perusrytmin ilman radioon mahdollisesti upotettua datakoodia.
[Kiinan taajuuksien ja matala–korkea-rakenteen tekninen kuvaus](https://patents.google.com/patent/CN106773636A/en).
Thaimaan ja Intian piippausrytmejä ei ole vielä varmennettu eikä lisätty valitsimeen.

BBC/Yle-valinnassa:
Viisi 100 ms:n merkkiä alkavat sekunneilla 55–59, ja viimeinen 500 ms:n merkki
alkaa tasatunnilla. Taajuus on 1000 Hz. Oletusmuotona on 48 kHz:n 16-bit mono;
koko 5,5 sekunnin rytmi generoidaan yhtenä PCM-puskurina. Lyhyet 1 ms:n reunat
ehkäisevät napsahduksia. [Signaalin määrittely: NGA, Radio Time Signals](https://msi.nga.mil/api/publications/download?key=16694477%2FSFH00000%2F117chapter2.pdf).

Pips soi laitteesta `plughw:CARD=Headphones,DEV=0`. Siihen kytketään aktiivikaiutin
tai erillinen vahvistin ja kaiutin. Nykyinen luuri pysyy Voice HATissa.
BBC/Yle- ja Kiina-testimerkit on vahvistettu kuuntelemalla tästä lähdöstä
voimakkuudella 20. Latenssia ei ole akustisesti kalibroitu: ohjelman ajoitusarvio
ei ole mitattu äänen saapumisaika.

Pips toimii omassa taustasäikeessään nykyisen `neitiaika.service`-palvelun sisällä,
erillään puhejonosta ja luurin laukaisusta. Käyttöön ei lisätä toista ajastinprosessia.
Prosessilukko estää kahta ajastinta käyttämästä samaa tilaa. Varattu tasatunti
tallennetaan `.local/pips-state.json`-tiedostoon ennen toistoa; myös uusi prosessi
ohittaa jo varatun ajankohdan. OFF peruuttaa odottavan tai käynnissä olevan sarjan.
Puhetilan ja kaupungin vaihtaminen eivät muuta pips-asetuksia.

Ensiasennuksen oletus on BBC/Yle, ON, voimakkuus 50 ja aikavyöhyke Europe/Helsinki.
Valinta ja muut asetukset tallennetaan `.local/pips.json`-tiedostoon. JSON sisältää
taajuuden, kestot, merkkimäärän, intervallin, äänilaitteen, näytetaajuuden,
voimakkuuden, latenssikorjauksen sekä hiljaiset tunnit. Muut JSON-asetusmuutokset
tulevat voimaan palvelun uudelleenkäynnistyksellä. Stream Deckin ÄÄNI −/+ säätää
edelleen vain luurin puhetta, pips-voimakkuus on erillinen.

Hiljaiset tunnit ovat oletuksena pois päältä. Kun `quiet_hours_enabled` on true,
oletusväli 23:00–07:00 käyttää `quiet_volume_percent`-tasoa (oletus 0 eli mykistys).
Yön yli jatkuva väli tuetaan. Positiivinen `latency_compensation_ms` aikaistaa
signaalia annetun millisekuntimäärän; oletus 0, koska fyysistä viivettä ei ole mitattu.

NTP-synkronointi vaaditaan oletuksena. Järjestelmän `NTPSynchronized` tarkistetaan
erillisessä taustasäikeessä sekunnin välein, jotta tarkistus ei katkaise äänivirtaa.
Yli 5 sekuntia vanhaan tarkistukseen ei luoteta. Yli 50 ms:n kellosiirtymä,
myöhästynyt aloitus tai äänijonon ajoitusvirhe keskeyttää sarjan. Puuttuva tai
virheellinen pips-laite ei vaihda lähtöä luuriin. Toimintoa ei ole akustisesti
kalibroitu ±100 ms:n tai tarkempiin tavoitteisiin.

Signaalin voi tallentaa tai testata erikseen (testi ei muuta seuraavaa tuntia):

```sh
python3 pips.py --wav .local/pips.wav
python3 pips.py --test --volume 20
```

Vanha tallennettu `signal`-valinta siirtyy SEKUNNIT-tilaan. Komentorivin `--signal`
on edelleen käytettävissä alkuperäiseen puhe+aikamerkki-ilmoitukseen ilman Stream
Deckiä. Jatkuvan puheen taustatuki on yhä ohjelmassa, mutta sillä ei ole omaa painiketta.
REST API jää jatkokehitykseen; nykyinen ohjaus toimii suoraan Pi:llä.
Alkuperäinen suunnitelma on tallessa `docs/project-bbc-pips-v0.1.txt`-tiedostossa.

Kuuden profiilin toteutuksen 69 testiä läpäistiin Macilla ja Pi:llä. Testit kattavat valitsimen,
ON/OFF-tilan ja profiilin erillisen tallennuksen, kaikkien profiilien loppuäänen ajoituksen sekä 5,5 sekunnin
PCM:n kestot, 1000 Hz:n taajuuden, hiljaiset välit, pitkän merkin ajoituksen,
latenssiasetuksen, hiljaiset tunnit, DST:n toistuvan tunnin, synkronoinnin puuttumisen,
kellosiirtymän, OFF-peruutuksen ja ajankohdan varaamisen ennen toistoa.
Kellosovitus lasketaan odotusaikana välimuistiin, jotta sen muodostaminen ei
viivästytä merkin aloitusta Pi 3:lla. Jokainen profiili käyttää omaa aloitusviivettään
niin, että yllä määritelty loppuääni alkaa tasatunnilla.
Pi 3:n erillisessä äänilaitetestissä Kiinan, Westminsterin ja Neidin toistot onnistuivat.
Kellosovituksen muodostaminen kesti noin 7,6 sekuntia; se tehdään siksi ennakkoon.
Pi:llä Voice HAT ja analoginen lähtö vastaanottivat samanaikaisesti PCM-ääntä.
Erillinen ajoitettu analoginen testisarja onnistui (ALSA-jonon ohjelmallinen
ajoitusarvio noin +0,032 ms); tämä ei mittaa akustista tarkkuutta. Myös kahden
ajastimen yhtäaikaisen käynnistymisen esto tarkistettiin Pi:n prosessilukolla.

Päivitys otettiin käyttöön 7.12.2026 klo 16.37.53 EET käyttäjän käynnistettyä
palvelun uudelleen. Palvelu oli aktiivinen (`NRestarts=0`, `ExecMainStatus=0`),
NTP-tarkistus hyväksyttiin ja ensimmäiseksi kohteeksi tuli klo 17.00.
Stream Deckin kolmannen painikkeen OFF → ON -vaihdot näkyivät lokissa klo 16.38,
ja enabled-arvo tallentui trueksi. Luurin puhetila säilyi SEKUNNIT-tilana ja
puheen voimakkuus 42:ssa. Myöhemmin analogisen kaiuttimen BBC/Yle- ja
Kiina-kuuntelukokeet onnistuivat; tasatuntimerkin akustinen mittaus on vielä tekemättä.

Tämän jälkeen käyttäjän pyynnöstä soitettiin yksi BBC pips -kuuntelutesti luurin
Voice HAT -lähtöön voimakkuudella 20. Käyttäjä vahvisti kuulleensa kaikki viisi
lyhyttä merkkiä ja viimeisen pitkän merkin. Tämä oli erillinen kuuntelutesti:
automaattisen tuntimerkin lähtö pysyi analogisessa 3,5 mm:n liitännässä ja sen
voimakkuus 50:ssä. Tasatuntiajastinta, seuraavaa ajankohtaa tai luurin puheasetuksia
ei muutettu. Kuuloketesti ei kalibroi ajoituksen akustista tarkkuutta.

Kuuden aikamerkin valitsin otettiin käyttöön 7.12.2026 klo 17.01.47 EET.
Palvelu käynnistyi onnistuneesti (`NRestarts=0`, `ExecMainStatus=0`), Stream Deck
yhdistyi ja kellon synkronointi hyväksyttiin. Käyttäjän fyysiset MERKKI-painallukset
klo 17.02 kiersivät kaikki kuusi profiilia takaisin BBC/Yle-valintaan. Valinta
tallentui, ON-tila säilyi ja luurin asetukset pysyivät SEKUNNIT/Neiti/42-arvoissa.
Seuraava automaattinen merkki oli klo 18.00. Äänilähtö pysyi Pi:n 3,5 mm:n liitännässä.

## Puhelinluurin kytkentä 7.12.2026

Luurin alkuperäinen mikrofonielementti irrotettiin ja sen tilalle jääneet
rungosta tulevat johdot yhdistettiin. Mikrofonin sovituspiirilevy ohitettiin:
kaapelin XLR-nastoihin 1–2 menevät valkoinen ja kuparinen johdin yhdistettiin
suoraan piirilevyltä irrotettuun siniseen ja mustaan johtimeen. Käyttäjä mittasi
XLR:n 1–2 välistä PTT painettuna 1,4 Ω ja vapautettuna OL. Kummastakaan ei ollut
johtavaa yhteyttä kuulokkeen nastoihin 3–4. Liitin ei enää ole alkuperäisen
Clear-Com-mikrofonikytkennän mukainen; se merkitään Neiti Ajan PTT-liittimeksi.

PTT:n kytkentäohje Pi:lle: XLR 1 → GND (fyysinen nasta 14), XLR 2 → GPIO23
(fyysinen nasta 16). Voice HATin 40-napaisen liittimen neliömäinen juotoskohta
on nasta 1. Käyttäjän kuvan asennossa GND ja GPIO23 ovat ylemmän rivin 7. ja 8.
juotoskohta vasemmalta. PTT:lle ei kytketä 5 V:n eikä 3,3 V:n käyttöjännitettä.

Kuuloke-elementin mitattu tasavirtavastus on 183 Ω ja XLR:n 3–4 väliltä
mitattiin 871 Ω. Erotus vastaa noin 680 Ω:n sarjavastusta, joka säilytettiin.
Käyttäjä kytki kuulokkeen Voice HATin kaiuttimen paikalle ja vahvisti äänen
kuuluvan; voimakkuus 30 jäi hänen mukaansa melko hiljaiseksi. Tämä kuunteluhavainto
ei ole kuulokkeen herkkyyden tai enimmäisäänenpaineen mittaus.
Molemmat kaiutinlähdöt ovat aktiivisia: XLR:n 3–4 muodostavat erillisen
kuulokepiirin, eikä kumpaakaan yhdistetä Pi:n GND:hen tai XLR:n nastaan 1.
Voimakkuusaluetta laajennettiin ohjelmassa 0–60:een alkuperäinen asetus säilyttäen;
uuden alueen kuuntelukoe on vielä tekemättä.

## Sää: valittu kaupunki, laukaisu luurista

SÄÄ valitsee tilan ilman puhetta. PTT lukee Stream Deckistä valitun kaupungin
sään. Tuetut kaupungit ovat Helsinki, Lontoo, Shanghai, Soul ja San Francisco.
Neiti puhuu suomea, RETRO englantia. Esimerkiksi:
”Sää Helsingissä, pilvistä. Lämpötila neljä astetta, tuuli kolme metriä sekunnissa.”
Lämpötila pyöristetään kokonaisiin Celsius-asteisiin
ja tuuli kokonaisiin metreihin sekunnissa.

Tiedot ovat [Open-Meteon](https://open-meteo.com/) mallipohjaisia nykyhetken
säätietoja kaupunkien keskustoista, eivät luurin omia mittauksia.
Lähde ja rajapinnan kuvaus: [Open-Meteo Weather Forecast API](https://open-meteo.com/en/docs).
Aineisto: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Sään haku tarvitsee internetin, API-avainta ei käytetä. Pi hakee kaikkien viiden
kaupungin tiedot yhdellä pyynnöllä käynnistyksessä ja 10 minuutin välein.
Epäonnistunutta hakua yritetään uudelleen minuutin kuluttua.

PTT ei odota verkkohakua: se käyttää `.local/weather-cache.json`-välimuistia.
Yli 30 minuuttia vanhaa tai yli 5 minuuttia tulevaisuudessa olevaa tietoa ei lueta.
Jos kelvollista tietoa ei ole, puhe on ”Säätietoja ei juuri nyt ole saatavilla.”
Kellonaika ja päivämäärä toimivat edelleen ilman verkkoa.

Nooran sanastoon lisättiin 42 paikallista sääkatkelmaa (yhteensä 217 WAV-tiedostoa).
Luvut käytetään olemassa olevasta sanastosta, myös miinusasteet ja yksikkömuodot
”yksi aste” sekä ”yksi metri sekunnissa” tuetaan. Puheen verkkoluontia ei käytetä
normaalissa säätoiminnossa. Puuttuvan katkelman varaääni on paikallinen eSpeak.
Testit kattavat kaupunkien erottelun, oikeat yksiköt, tuoreuden, virheelliset
vastaukset, välimuistin palautumisen ja paikallisen puheen muodostamisen.

Sääpuhe lyhennettiin käyttäjän toiveesta muotoon ”Sää Helsingissä, pilvistä.
Lämpötila neljä astetta, tuuli kuusi metriä sekunnissa.” Yhdeksän paikallista
katkelmaa luotiin uudelleen, muut 208 säilytettiin samoina. Kaikkien 217
katkelman SHA-256-tarkisteet sekä tekstien vastaavuus manifestiin tarkistettiin.
Uusi esimerkkipuhe kestää noin 7,03 sekuntia. Kaikki 52 testiä läpäistiin Macilla
ja Pi:llä. Palvelu käynnistettiin uudelleen 7.12.2026 klo 13.19.59 EET;
PTT-laukaisuista näkyi uusi sanamuoto Helsingille, Lontoolle, San Franciscolle
ja Shanghaille. Palvelu oli aktiivinen ilman kaatumisia (`NRestarts=0`).

## Päivämäärän paikallinen puhe

Neiti sanoo esimerkiksi ”Tänään on maanantai, seitsemäs joulukuuta
kaksituhattakaksikymmentäkuusi.” RETRO sanoo vastaavan päivän englanniksi.
Päivä esitetään järjestyslukuna ja kuukausi nimellä; vertaa
[Kielitoimiston päiväysohjetta](https://kielitoimistonohjepankki.fi/ohje/ajanilmaukset-paivays-ja-vuosiluku/).

Päivämäärä luetaan valitun aikavyöhykkeen laukaisuhetkestä. Neiti käyttää
paikallisia viikonpäivä-, järjestysluku- ja kuukausikatkelmia. Vuosi muodostetaan
tuhansien, satojen ja loppuosan katkelmista: sama kirjasto kattaa vuodet 1–9999.
Puhetta ei muodosteta verkossa laukaisun yhteydessä.

Kellonaikakirjaston 66 katkelmaa täydennettiin 109 uudella katkelmalla:
päivämäärän aloitus, 7 viikonpäivää, 12 kuukautta, 31 järjestyslukua, luvut 60–99,
9 satalukua ja 9 tuhatlukua. Kaikkien 175 WAV-tiedoston SHA-256-tarkisteet
vahvistettiin Pi:llä ja Macin varmuuskopiossa. Nykyisen päivän Neiti-tallenne
muodostui paikallisesti noin kuuden sekunnin mittaiseksi puheeksi.

Testit kattavat koko karkausvuoden päivät, kaikki vuosiluvut 1–9999,
aikavyöhykkeen vaihtaman päivämäärän, tilavalinnan hiljaisuuden, erillisen
laukaisun sekä jatkuvan tilan palautumisen käynnistyksessä ilman automaattista puhetta.

## RETRO: englanninkielinen robotti

Käyttäjä kuunteli kolme paikallista vaihtoehtoa ja valitsi **English robot**
(`robot-en`). Se käyttää eSpeak NG:n `en-us+robosoft3`-varianttia, nopeutta 140,
äänenkorkeutta 25 ja vaihteluväliä 0. Tasainen äänenkorkeus tekee siitä aiempaa
mekaanisemman. Puhe syntyy kokonaan Pi:llä eikä tarvitse verkkoa.

Valinta on `.local/retro-settings.json`-tiedostossa:

```json
{"preset": "robot-en"}
```

Muut säilytetyt vaihtoehdot ovat `robot-fi` (suomirobotti) ja `computer-en`
(englanninkielinen Klatt-ääni, 8-bittinen kvantisointi ja matalamman näytetaajuuden
vaikutelma). Kuuntelunäytteet ja niiden tiedot ovat `.local/retro-samples`-kansiossa.
Näytteet voi luoda uudelleen komennolla `python3 scripts/retro-samples.py`.

RETRO kertoo englanniksi myös tunnit, minuutit, sekunnit ja aikamerkin johdannon.
SEKUNNIT käyttää muotoa ”At the tone, the time will be…” ja AIKAMERKKI muotoa
”At the next tone, the time will be…”. Neiti-painike käyttää suomea.
Aikamerkin ajoitus ja toiston pysäytys toimivat molemmilla kielillä samalla tavalla.

Komentorivillä `--voice retro` käyttää valittua robottiprofiilia. Alkuperäinen
`--voice espeak` on säilytetty. Vanhat Stream Deckin `espeak`-asetukset tulkitaan
RETRO-valinnaksi. Uudet valinnat tallennetaan tunnuksella `retro`.

Neiti-painiketekstin ja uuden RETRO-äänen käyttöönotto vahvistettiin 7.12.2026
käyttäjän käynnistettyä palvelun uudelleen. Ladatun painikesivun kuvassa näkyy
”Neiti”. Pi:n lokissa RETRO-painikkeen aikailmoitukset ovat englanniksi, ja
erillinen englanninkielinen toistotesti onnistui. Palvelu on `enabled`/`active`,
eikä käynnistysvirheitä tai kaatumisia havaittu (`ExecMainStatus=0`, `NRestarts=0`).

## Naisäänien kuuntelukokeilu

Käyttäjän toiveena on luonnollisempi suomenkielinen naisääni. Satu- ja Noora-näytteet
kuunneltiin Voice HATin kaiuttimesta. Käyttäjä valitsi Nooran, joka on nyt otettu
käyttöön automaattisesti käynnistyvässä kellopalvelussa.

- **Satu:** Macille asennettu suomalainen järjestelmä-ääni. Näyte tehtiin Macin
  `say`-ohjelmalla ja muunnettiin 24 kHz:n 16-bit mono-WAV-tiedostoksi.
- **Noora:** `fi-FI-NooraNeural`. Näyte muodostettiin Microsoft Edgen
  verkkopuhepalvelussa `edge-tts`-asiakkaalla. Tämänhetkinen palvelun ääniluettelo
  ilmoittaa Nooran naisääneksi ja suomenkieliseksi. Luonti tarvitsee verkon;
  tallennetun WAV-tiedoston toisto toimii paikallisesti.
- **Selma:** Microsoftin Azure-ääniluettelossa on myös `fi-FI-SelmaNeural`, mutta
  se ei ollut käytetyn Edge-yhteyden saatavilla. Selma-näytettä ei ole luotu.

Lähteet: [Microsoftin ääniluettelo](https://learn.microsoft.com/fi-fi/azure/ai-services/speech-service/language-support)
ja [edge-tts-projekti](https://github.com/rany2/edge-tts). `edge-tts` on epävirallinen
verkkopalvelun asiakas; sitä käytettiin vain puhekirjaston valmisteluun.
Nykyinen painiketoiminto ei käytä verkkopuhepalvelua.

Pi:n erillisessä `.venv-voices`-ympäristössä on `edge-tts==7.4.2` ja
`miniaudio==1.73`. Näytteiden valmistelu:

```sh
.venv-voices/bin/python scripts/voice-samples.py
```

Tiedostot ovat Pi:llä projektin `.local/voice-tests`-kansiossa:
`satu-quiet.wav`, `noora-quiet.wav`, Nooran alkuperäinen MP3 ja luontitiedot
`manifest.json`. WAV-näytteiden amplitudi on vaimennettu kymmenesosaan.
Näytteissä käytetään samaa esimerkkiaikaa 22.30; ne eivät ilmoita nykyistä aikaa
eivätkä sisällä oikeaan hetkeen ajoitettua aikamerkkiä.

Näytteen voi soittaa Pi:llä näin:

```sh
aplay -q -D plughw:CARD=sndrpigooglevoi,DEV=0 ~/neitiaika/.local/voice-tests/noora-quiet.wav
```

## Noora kellon käytössä

Palvelu käynnistää ohjelman valinnoilla `--voice noora-local --signal`. Tunnit,
minuutit ja sekunnit kootaan paikallisista WAV-tiedostoista. Kirjasto sisältää
luvut 0–59, kolme aloitusfraasia, sanan ”ja” sekä muodot ”sekunti” ja ”sekuntia”:
yhteensä 66 kellonaikakatkelmaa, joilla katetaan kaikki vuorokauden kellonajat.
Päivämäärä- ja säälaajennusten kanssa koko kirjastossa on 217 tiedostoa.

Kirjasto on `.local/voices/noora-clock-v1`-kansiossa. Sen `manifest.json` sisältää
alkuperäiset tekstit, äänen tunnisteen ja tiedostojen SHA-256-tarkisteet. Katkelmat
ovat 24 kHz / 16-bit mono-WAV-tiedostoja, jotka on vaimennettu etukäteen
oletusvoimakkuuteen 10 ja joista on rajattu ylimääräiset alku- ja lopputauot.
Ohjelma yhdistää katkelmat 70 ms:n väleillä ja säilyttää luetut katkelmat muistissa.

Painallus ei koskaan käynnistä puheen verkkoluontia. Jos paikallinen tiedosto
puuttuu tai on vioittunut, varaääni on paikallinen eSpeak. Nooran puhekirjaston
luominen tarvitsee verkon, toisto ja kokoaminen eivät. NTP-synkronointi toimii
edelleen erikseen eikä äänivalinta muuta järjestelmäkelloa.

Kirjaston voi luoda uudelleen projektikansiossa. Olemassa oleva katkelma säilytetään,
kun sen teksti ja SHA-256-tarkiste vastaavat manifestia ja WAV-muoto on kelvollinen.
Muuttunut teksti luodaan uudelleen. Vain valmistelussa tarvitaan `.venv-voices`-ympäristöä:

```sh
python3 -m venv .venv-voices
.venv-voices/bin/python -m pip install -r requirements-voices.txt
.venv-voices/bin/python scripts/prepare-noora-clock.py
python3 neitiaika.py --voice noora-local --signal --volume 10
```

Valmistelussa käytetään enintään kahta verkkopyyntöä samanaikaisesti.
217 katkelmaa on luotu. Kaikkien Macille varmuuskopioitujen katkelmien eheys
on tarkistettu manifestin SHA-256-tarkisteilla. Varmuuskopio on projektin
vastaavassa `.local/voices`-kansiossa.

Aiempi `--voice noora` on säilytetty vertailuun. Se muodostaa kokonaisia lauseita
verkossa ja käyttää `.local/audio-cache/noora-v1`-välimuistia. Uuden lauseen
valmistelu vei mittauksessa 4,476 s ja tallenteen luku 0,299 s; tästä johtui
käyttäjän havaitsema noin viiden sekunnin aloitusviive.

Paikallisen kirjaston ensimmäinen yhdistely vei mittauksessa 0,0079 s ja muistista
yhdistely 0,0027 s. Puheen alun ohjelmallinen viivearvio oli 68,5 ms. Käyttäjä
vahvisti painikkeella välittömän tuntuman ja hyväksyi puheen rytmin. Tämä arvio
ei sisällä erikseen mitattua fyysistä painikekosketusta tai kaiuttimen kalibrointia.
Palvelun kahden painikekokeen viivearviot olivat 91,9 ja 71,6 ms; aikamerkit
toistuivat molemmissa. Palvelu pysyi käynnissä ilman virheitä tai uudelleenkäynnistyksiä.

`python3 neitiaika.py --voice espeak` käyttää alkuperäistä paikallista puhesynteesiä.
Komentorivin oletus on edelleen `espeak`; palvelutiedostossa Noora on valittu
erikseen. Palvelun päivitys tehdään `scripts/install-service.sh`-asennuksella,
joka tarkistaa palvelumäärityksen ja käynnistää palvelun uudelleen.

Tarkistettu Macilla ja Pi:llä: 44 ohjelmistotestiä, mukaan lukien tallennetun
puheen käyttö ilman verkkoluontia, äänenvoimakkuus sekä varaäänen käyttö
verkkoluonnin aikakatkaisussa ja vioittuneen tallenteen tapauksessa sekä
aikamerkin kohdistus, vuorokauden/vuoden vaihde ja myöhästyneen merkin peruminen.
Paikallisen katkelmakirjaston testit tarkistavat koko kellonaikavalikoiman,
verkkoluonnin puuttumisen, katkelmien muistissa säilyttämisen ja paikallisen varaäänen.

## Sekunnit ja aikamerkki

```sh
python3 neitiaika.py --voice noora-local --signal
python3 neitiaika.py --voice noora-local --button --signal
python3 neitiaika.py --signal --dry-run
```

`--signal` valitsee tulevan tasakymmenen sekunnin (00, 10, 20, 30, 40 tai 50).
Noora sanoo esimerkiksi ”Seuraavalla äänimerkillä kello on kaksikymmentäkolme
kaksikymmentä ja kolmekymmentä sekuntia.” Puheen jälkeen odotetaan merkkiä.
Kohde valitaan tavallisesti 10–20 sekunnin päähän painalluksesta. Puhe alkaa
paikallisessa tilassa heti, ja puheen jälkeen odotetaan ilmoitettua merkkiä.
Jos valmistelu poikkeuksellisesti vie liikaa aikaa (esimerkiksi käytettäessä
aiempaa `--voice noora` -verkkotilaa), kohdeaika valitaan uudelleen ennen puhetta.

Puhe ja 100 ms:n pituinen 1 kHz:n merkki toistetaan samassa ALSA-virrassa.
Hiljaisuuden pituus lasketaan järjestelmäkellosta ja `snd_pcm_delay`-funktion
raportoimasta jonosta; merkin alussa ei käynnistetä uutta toisto-ohjelmaa.
Puskurointivirhe, ohitettu määräaika tai järjestelmäkellon hyppäys peruu merkin.
[ALSA:n toistoviiveen dokumentaatio](https://www.alsa-project.org/alsa-doc/alsa-lib/group___p_c_m.html).

Pi:n kertaluonteinen Noora-koe onnistui. ALSA-jonosta laskettu ajoitusarvio oli
noin +0,03 ms tavoitteesta. Tämä on ohjelmiston arvio, ei fyysisestä
kaiutinulostulosta mitattu absoluuttinen tarkkuus. Fyysistä viivettä ei vielä ole
kalibroitu. Ajan oikeellisuus riippuu Pi:n järjestelmäkellosta; NTP oli testissä synkronoitu.

Komentorivin `--seconds` säilyttää erillisen perustilan: se lukee nykyajan sekunnit
mukaan puheeseen ilman ajoitettua merkkiä. Stream Deckin SEKUNNIT-painike käyttää
sen sijaan yllä kuvattua lyhyttä merkillä kohdistettua ilmoitusta.

## 1. Valmistele Raspberry Pi

1. Asenna Macille [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
2. Valitse laitteeksi Raspberry Pi 3 ja käyttöjärjestelmäksi Raspberry Pi OS Lite.
   Käytä Imagerin kyseiselle laitteelle tarjoamaa nykyistä versiota. Kirjaa valittu
   versio ylös; Voice HAT V1:n toimivuus varmistetaan erikseen.
3. Valitse oikea microSD-kortti. Kirjoittaminen tyhjentää valitun kortin.
4. Tee mukautukset: laitteen nimi `neitiaika`, oma käyttäjätunnus ja salasana,
   aikavyöhyke `Europe/Helsinki` ja SSH käyttöön. Käytä SSH-avainta, jos sellainen
   on jo käytössä. Muussa tapauksessa salasana käy ensimmäiseen lähiverkkotestiin.
5. Käytä verkkokaapelia tai määritä Wi-Fi. 2,4 GHz:n verkko sopii myös alkuperäiselle
   Pi 3 Model B:lle. Valitse oikea Wi-Fi-maa, Suomessa `FI`.
6. Kirjoita ja varmista kortti Imagerilla, irrota kortti turvallisesti ja aseta se
   virrattomaan Pi:hin. Jätä nykyinen kaiutin paikalleen, luuri vielä irti.
7. Kytke verkkokaapeli tarvittaessa ja virta. Odota ensimmäistä käynnistymistä muutama minuutti.

Imagerin kenttien nimet voivat vaihdella versiosta riippuen.
[Virallinen asennusohje](https://www.raspberrypi.com/documentation/computers/imager.html).

## 2. Yhdistä ja tarkista laite

Avaa Macin Pääte. Korvaa `OMA_TUNNUS` Imagerissa valitsemallasi käyttäjätunnuksella:

```sh
ssh OMA_TUNNUS@neitiaika.local
```

Jos nimi ei löydy, käytä reitittimen laitelistasta löytyvää Pi:n IP-osoitetta.
Ensimmäisellä yhteydellä tarkista, että osoite kuuluu omalle Pi:lle.
Älä lähetä salasanaa tai yksityistä SSH-avainta keskusteluun.

Seuraavat komennot ajetaan Pi:llä. Ne lukevat tilan muuttamatta asetuksia:

```sh
cat /etc/os-release
uname -a
cat /proc/device-tree/model
aplay -l
timedatectl status
ls /boot/firmware/overlays/googlevoicehat-soundcard.dtbo /boot/overlays/googlevoicehat-soundcard.dtbo
```

Viimeinen komento voi ilmoittaa toisen tai molemmat polut puuttuviksi. Tallenna
tulokset jatkotyötä varten. Tarkistamme niiden perusteella Voice HATin asetukset;
ääniasetuksia ei muuteta sokkona. V1 Voice HAT ja V2 Voice Bonnet ovat eri laitteita.

## 3. Kokeile ohjelmaa

Ohjelma tarvitsee Python 3.9+:n ja aikavyöhyketiedot, mutta ei Python-lisäpaketteja.
Projektikansiossa voi testata pelkän puhetekstin myös Macilla:

```sh
python3 neitiaika.py --dry-run
python3 neitiaika.py --dry-run --seconds
python3 -m unittest discover -s tests -v
```

Puhetta varten asenna Pi:lle eSpeak NG, kun SSH toimii:

```sh
sudo apt update
sudo apt install python3 espeak-ng alsa-utils tzdata
```

Kun projektikansio on kopioitu Pi:lle ja kaiuttimen toiminta varmistettu,
aja siellä projektikansiossa:

```sh
python3 neitiaika.py --volume 10
```

Ohjelma generoi puheen valitulla moottorilla ja toistaa sen perustilassa ALSA:n
`aplay`-ohjelmalla ja aikamerkkitilassa suoraan ALSA-kirjastolla Voice HATille.
Kortti valitaan nimellä, joten korttinumeron vaihtuminen ei ohjaa
ääntä vahingossa toiseen lähtöön. `--device` voi vaihtaa ALSA-laitteen.
`--volume` säätää puhesynteesin amplitudia välillä 0–100; se ei ole mitattu
äänenpainetaso. Oletusarvo on 10, jolla lyhyt testi kuului kaiuttimesta.

Voice HAT V1:n painikekuuntelu käynnistyy Pi:llä projektikansiossa:

```sh
python3 neitiaika.py --button
```

Ohjelma odottaa BCM GPIO 23:n painiketta (aktiivinen maahan, sisäinen ylösveto).
Yksi painallus tuottaa yhden ilmoituksen. Pitkä painallus ei toista puhetta,
eikä puheen aikana tehdä toistojonoa. Ctrl+C lopettaa kuuntelun.
Perustilassa kellonaika luetaan jokaisella painalluksella uudestaan;
aikamerkkitilassa valitaan tuleva kohdeaika.
Painikekuuntelun [GPIO Zero -ohje](https://gpiozero.readthedocs.io/en/stable/api_input.html).

Oletusaikavyöhyke on `Europe/Helsinki`, joka huomioi kesäajan. Esimerkiksi
`--timezone Europe/London` vaihtaa ohjelman käyttämän vyöhykkeen.
Ohjelma lukee järjestelmäkelloa eikä itse synkronoi sitä: tarkistamme NTP:n Pi:llä.
`--seconds` kertoo lukuhetken sekunnit. `--signal` ilmoittaa tulevan merkin ajan
ja ajoittaa äänimerkin sen kohdalle.

Puheen muodostus (`time_phrase`) ja puhemoottorit (`EspeakSpeech`, `NooraSpeech`)
on erotettu. Piper ja muut tallennelähteet voidaan lisätä myöhemmin.
[eSpeak NG:n käyttöohje](https://github.com/espeak-ng/espeak-ng/blob/master/docs/guide.md).

## Seuraava laitteella tehtävä vaihe

Valmisteltu asennus `scripts/setup-voicehat.sh` asentaa tarvittavat paketit, ottaa
varmuuskopion käynnistysasetuksista ja lisää Voice HAT V1:n overlayn. Se yrittää
ladata ajurin myös heti. Se ei muuta sudo-oikeuksia, toista ääntä eikä käynnistä
laitetta automaattisesti uudelleen. Asennus tarvitsee ylläpito-oikeudet.
Voice HAT V1:n [valmistajan ajuriohje](https://github.com/google/aiyprojects-raspbian/blob/aiyprojects/docs/voice.md).

Asennustiedostojen siirron jälkeen suorita Macin Päätteessä:

```sh
ssh -t neitiaika@neitiaika.local 'sudo bash /home/neitiaika/neitiaika/scripts/setup-voicehat.sh'
```

Kaiuttimen lyhyt puhetesti ja painikkeella laukaistu oikean kellonajan puhuminen
on vahvistettu. Ensimmäinen onnistumiskriteeri on täyttynyt.

Kun käsin käynnistetty painikekuuntelu on lopetettu, automaattikäynnistyksen voi
asentaa Macin Päätteestä:

```sh
ssh -t neitiaika@neitiaika.local 'sudo bash /home/neitiaika/neitiaika/scripts/install-service.sh'
```

Palvelu suoritetaan tavallisena `neitiaika`-käyttäjänä ja käynnistetään jatkossa
Pi:n mukana. Se ei puhu itsestään käynnistyksessä. Palvelun tilaa ja lokia voi
lukea Pi:llä komennoilla `systemctl status neitiaika.service` ja
`journalctl -u neitiaika.service -n 30 --no-pager`.

Alkuperäiset suunnittelumuistiot ovat `docs/`-kansiossa. Ne kuvaavat myös
myöhempiä tavoitteita, kuten Assmann-laitteen tutkimista ja REST API:a;
niiden vanhat tilalistat eivät kuvaa kaikkia nykyisen toteutuksen ominaisuuksia.
