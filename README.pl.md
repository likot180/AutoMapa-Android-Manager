# AutoMapa Android Manager

Aplikacja desktopowa do zarządzania danymi AutoMapa (`pl.aqurat.automapa`) na urządzeniu z Androidem
przez ADB: kopie zapasowe i ich przywracanie, instalacja programu (APK) i wgrywanie map.
Interfejs jest wzorowany na Ustawieniach Windows 11 (jasny i ciemny motyw, zaokrąglone sekcje,
pasek boczny z zakładkami).

## Nowości w 1.3.0

- Mapa: przesuwanie punktów (przeciągnięcie zaznaczonego znacznika albo „Przesuń” z menu), menu prawego przycisku, grupowanie
  nakładających się punktów, podpowiedzi przycisków i pamięć podręczna kafelków na dysku.
- Pola tekstowe: menu Wytnij / Kopiuj / Wklej / Zaznacz wszystko i przycisk × czyszczący zawartość.
- Tabela ulubionych: kliknięcie poza polem zapisuje zmianę, a pustej nazwy punktu nie da się zapisać.

Autor: Piotr Deres ([likoton.pl](https://likoton.pl)). Licencja: GNU AGPL v3 (plik `LICENSE`).
Kod źródłowy: https://github.com/likot180/AutoMapa-Android-Manager. English version: [README.md](README.md).

## Uruchamianie

- **Instalator Windows:** dla Windows dostępny jest program instalacyjny.
- **Gotowa paczka (Windows, bez instalacji):** rozpakuj `AutoMapaAndroidManager-<wersja>-windows.zip` i uruchom
  `AutoMapa Android Manager.exe`. Paczka zawiera Pythona, adb i obsługę 7z – nic nie trzeba doinstalowywać.
  Niepodpisany plik .exe może wywołać ostrzeżenie SmartScreen („Więcej informacji” → „Uruchom mimo to”).
- **Ze źródeł:** Python 3.10+ (Tkinter jest w standardowej instalacji; brak innych zależności).
  - Windows: `run.bat` albo `python main.py`
  - Linux / macOS: `./run.sh`. Aplikacja używa dołączonego `tools/adb-linux` / `tools/adb-darwin`
    (Android SDK Platform-Tools), a gdy ich brakuje – `adb` z `PATH`.

Na telefonie włącz debugowanie USB (Opcje programisty) i zaakceptuj komunikat „Zezwolić na debugowanie USB?”
(zaznacz „Zawsze zezwalaj”, żeby nie pytało ponownie).

## Zakładki

- **Połączenie** – status urządzenia (USB i Wi-Fi), odświeżanie, instrukcja włączenia debugowania USB (gdy nie
  wykryto urządzenia), okno **Wi-Fi…** (tryb TCP/IP przez USB, połączenie z adresem, parowanie Android 11+ kodem lub skanowaniem kodu QR)
  i **Wyłącz debugowanie…** (USB, opcje programisty, debugowanie bezprzewodowe).
- **Kopia zapasowa → Utwórz** – „Wszystko” (cały `/Android/obb/pl.aqurat.automapa/AutoMapa`) albo wybrane
  pozycje: Data, Settings, Colors, Routes, Trace, Sound, Maps, AutoMapa.lic – z rozmiarami. Dane trafiają do katalogu tymczasowego, są pakowane (7z/zip/tar.gz/tar.xz) i katalog tymczasowy jest usuwany. Dla „Wszystko” i „Dane użytkownika” można dołączyć dane z pamięci Androida (`Android/data/pl.aqurat.automapa` oraz, o ile to możliwe, prywatne dane przez `run-as` – best effort).
- **Kopia zapasowa → Przywróć** – całość lub wybrane pozycje; katalogi są tworzone albo zastępowane
  (opcja „Zastąp istniejące katalogi”). Przed przywracaniem aplikacja jest zatrzymywana (`am force-stop`).
- **Instalacja → Program** – wybór pliku APK i instalacja z nadpisaniem (`adb install -r -t -d -f --user <ID>`).
  Instalacja idzie jawnie dla użytkownika aktywnego na ekranie (`am get-current-user`), bo bez `--user` Android
  potrafi zainstalować aplikację dla innego konta i wtedy nie ma jej na liście aplikacji. Po instalacji aplikacja sprawdza widoczność pakietu i w razie potrzeby wykonuje `pm install-existing --user <ID>`. Gdy Android odrzuci starszą wersję (`INSTALL_FAILED_VERSION_DOWNGRADE`), aplikacja proponuje odinstalowanie obecnej (`pm uninstall -k`, z zachowaniem danych aplikacji) i zainstalowanie wybranej; najpierw zrób kopię zapasową, bo system może usunąć folder `Android/obb`. Odnośniki do automapa.pl (oficjalny APK) i apkpure.com (starsze wersje – po ich instalacji pobieranie map z poziomu aplikacji może nie działać).
- **Instalacja → Mapy** – wybór pliku ZIP z mapą (np. `aAM_Polska_2609_6.1774.zip`), wybór nośnika (pamięć
  wewnętrzna lub wykryta karta pamięci) i wgranie do `<nośnik>/Android/obb/pl.aqurat.automapa/AutoMapa/Maps/<Polska|Europe>`. Rodzaj mapy aplikacja rozpoznaje sama: najpierw po nazwie w pliku `version.info`, potem po zawartości archiwum (jeden plik `PL.all.c` = Polska, wiele plików `XX.all.c` = Europe), na końcu po nazwie pliku ZIP. Brakujące katalogi są tworzone, a istniejące pliki mapy – usuwane i wgrywane od nowa. Mapy oficjalne: https://www.automapa.pl/nawigacja/pobierz (W Androidzie `/sdcard` to wewnętrzna pamięć współdzielona, a nie karta pamięci.)
- **Ustawienia** – język (systemowy/polski/angielski), motyw (systemowy/jasny/ciemny), format archiwum, dziennik operacji włączony/wyłączony (domyślnie wyłączony; po włączeniu jest domyślnie ukryty i można go pokazać w pasku postępu), grupowanie punktów na mapie (domyślnie włączone). Konfiguracja: `%APPDATA%\AutoMapaManager\config.json` (Linux `~/.config`, macOS `~/Library/Application Support`).
- **Punkty ulubione → Edytuj** – wczytanie `default.fav.xml` z urządzenia, pliku lub kopii zapasowej (i scalanie kolejnych plików),
  edycja punktów w tabeli (nazwa, opis, współrzędne, typ, kolekcja), dodawanie punktów, sortowanie, zaznaczanie polami wyboru, usuwanie i przenoszenie grup punktów, usuwanie kolekcji, kolory kolekcji, import z CSV/GPX/KML z dopasowaniem pól, eksport do CSV/GPX/KML, pokazanie punktów na wbudowanej mapie OpenStreetMap (lub w przeglądarce z Leaflet),
  wysłanie na urządzenie (poprzedni plik z urządzenia jest wcześniej zachowywany w kopii). Typ punktu jest pokazany jako ikona w tabeli, na listach typów i na mapie.
  Edycję komórki zatwierdza Enter lub kliknięcie poza polem (Esc anuluje); nazwa punktu nie może być pusta.
  Okno **Mapa** („Punkty ulubione na mapie”) ma wspólną wyszukiwarkę (adresy przez OpenStreetMap Nominatim i punkty ulubione), dodawanie punktu
  w znalezionym adresie lub w miejscu wskazanym na mapie (z odwrotnym geokodowaniem), legendę z filtrem kolekcji (pokaż/ukryj kolekcję), przycisk centrowania na widocznych punktach, dymek punktu, menu prawego przycisku (edytuj, przesuń, usuń, dodaj punkt, skopiuj współrzędne), przesuwanie punktu przez przeciągnięcie zaznaczonego znacznika (Esc anuluje, Ctrl+Z cofa), pełny ekran (F11 lub przycisk) i pasek tytułu zgodny z motywem.
  Nakładające się punkty łączą się w grupę z liczbą: kliknięcie przybliża mapę, a punkty w tym samym miejscu rozsuwa
  wachlarzem. Przyciski mapy i legendy mają podpowiedzi. Pobrane kafelki są przechowywane w podfolderze `tiles` katalogu
  konfiguracji (14 dni bez ponownego pobierania, maks. 300 MB; odwiedzone miejsca widać też bez sieci).
- **Punkty ulubione → Konwertuj** – konwersja pliku ulubionych w starym formacie `.fav` (zwykle `default.fav`) na `.fav.xml`
  (zawsze `default.fav.xml`); wynik domyślnie trafia obok pliku źródłowego.
- **O programie** – wersje aplikacji, ADB i 7-Zip, autor, licencje (jedno okno: AGPL aplikacji, wykaz dołączonych  składników i pełne teksty ich licencji), linki do wsparcia.

Gdy trwa operacja, na dole okna (obok przycisków Ustawienia i O programie) pojawia się pasek postępu: nazwa
operacji, bieżący komunikat, procenty i przycisk Anuluj. Jeśli urządzenie zostanie rozłączone w trakcie operacji, jest ona przerywana krótkim komunikatem zamiast surowych błędów adb. Komunikaty adb w oknie Wi-Fi są tłumaczone na język interfejsu. Przy zamykaniu aplikacja pyta, czy wyłączyć też serwer adb.

Pola tekstowe mają menu prawego przycisku (Wytnij, Kopiuj, Wklej, Zaznacz wszystko) i przycisk × czyszczący zawartość.

## Struktura archiwum kopii

```
AutoMapa/<Colors|Data|Maps|Routes|Settings|Sound|Trace|AutoMapa.lic>
AndroidData/          (opcjonalnie)
AppPrivate/run_as.tar (opcjonalnie)
backup_info.json
```

## Uwagi

- Podczas kopii, przywracania i wgrywania map potrzeba wolnego miejsca na dysku komputera (katalog tymczasowy powstaje obok archiwum / pliku ZIP).
- Uruchomiony serwer adb blokuje usunięcie lub aktualizację folderu programu – wybierz „Tak” przy zamykaniu albo wykonaj `adb kill-server`.
- Wyłączenie debugowania USB rozłącza telefon – ponowne włączenie jest możliwe tylko na urządzeniu.
- Zapis na kartę pamięci przez ADB zależy od wersji Androida i producenta; przy odmowie dostępu aplikacja pokaże błąd.
- Ustawienia, które AutoMapa zapisuje w samym systemie Android (SharedPreferences), nie są objęte kopią: Android nie udostępnia ich przez ADB, a są osobne dla każdego użytkownika Androida, więc po przywróceniu część ustawień może się różnić.

## Zawartość folderu

```
main.py, automapa_manager/   kod aplikacji
tools/adb-win/               adb.exe, AdbWinApi.dll, AdbWinUsbApi.dll, NOTICE.txt (Android SDK Platform-Tools)
tools/adb-linux/             adb, lib64/, NOTICE.txt (Android SDK Platform-Tools dla Linuksa)
tools/adb-darwin/            adb, lib64/, NOTICE.txt (Android SDK Platform-Tools dla macOS)
tools/7zr.exe                7-Zip (GNU LGPL) dla formatu 7z
assets/                      ikony i logotypy
LICENSE, THIRD_PARTY_NOTICES.txt, licenses/   informacje licencyjne
run.bat, run.sh, requirements.txt             skrypty uruchomieniowe i opcjonalna zależność py7zr
```

Format 7z na Linuksie/macOS: zainstaluj `p7zip`/`7zz` lub `pip install py7zr`; bez tego dostępne są zip, tar.gz i tar.xz.

## Licencja

GNU Affero General Public License v3.0 – pełny tekst w pliku `LICENSE` oraz w oknie „O programie”.
Wykorzystuje Android Debug Bridge (Google; licencje w `tools/adb-*/NOTICE.txt`) i 7-Zip (GNU LGPL). Licencje wszystkich dołączonych składników: `THIRD_PARTY_NOTICES.txt` i folder `licenses/`.
