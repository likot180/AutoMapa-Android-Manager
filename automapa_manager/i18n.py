"""Tłumaczenia interfejsu (polski / angielski)."""
from __future__ import annotations

import os
import sys

S: dict[str, tuple[str, str]] = {}  # klucz -> (pl, en)


def _(key: str, pl: str, en: str) -> None:
    S[key] = (pl, en)


# --- ogólne ---------------------------------------------------------------
_("app_title", "AutoMapa Android Manager", "AutoMapa Android Manager")
_("btn_yes", "Tak", "Yes")
_("btn_no", "Nie", "No")
_("nav_connection", "Połączenie", "Connection")
_("nav_backup", "Kopia zapasowa", "Backup")
_("nav_create", "Utwórz", "Create")
_("nav_restore", "Przywróć", "Restore")
_("nav_install", "Instalacja", "Install")
_("nav_settings", "Ustawienia", "Settings")
_("page_connection", "Połączenie", "Connection")
_("page_create", "Utwórz kopię zapasową", "Create a backup")
_("page_restore", "Przywróć kopię zapasową", "Restore a backup")
_("page_install", "Instalacja", "Installation")
_("page_settings", "Ustawienia", "Settings")
_("sidebar_no_device", "Brak urządzenia", "No device")
_("btn_refresh", "Odśwież", "Refresh")
_("btn_wifi", "Wi-Fi…", "Wi-Fi…")
_("btn_disable", "Wyłącz debugowanie…", "Turn off debugging…")
_("btn_browse", "Przeglądaj…", "Browse…")
_("btn_cancel", "Anuluj", "Cancel")
_("btn_close", "Zamknij", "Close")
_("btn_ok", "OK", "OK")
_("error", "Błąd", "Error")
_("info", "Informacja", "Information")
_("confirm", "Potwierdzenie", "Confirmation")

# --- stan urządzenia ------------------------------------------------------
_("st_checking", "Sprawdzanie urządzenia…", "Checking device…")
_("st_adb_missing_title", "Nie znaleziono programu adb", "adb was not found")
_("st_adb_missing_detail",
  "Umieść platform-tools w folderze tools/adb-win (Windows), tools/adb-linux lub tools/adb-darwin obok aplikacji albo dodaj adb do zmiennej PATH.",
  "Put platform-tools in the tools/adb-win (Windows), tools/adb-linux or tools/adb-darwin folder next to the app, or add adb to PATH.")
_("st_adb_error_title", "Błąd programu adb", "adb error")
_("st_nodev_title", "Nie wykryto urządzenia", "No device detected")
_("st_nodev_short",
  "Podłącz telefon kablem USB albo połącz się przez Wi-Fi, a następnie kliknij „Odśwież”.",
  "Connect the phone with a USB cable or connect over Wi-Fi, then click “Refresh”.")
_("instr_title", "Jak włączyć debugowanie USB", "How to enable USB debugging")
_("st_nodev_detail",
  "Podłącz telefon kablem USB (kabel musi przesyłać dane) i włącz debugowanie USB:\n\n"
  "1.  Ustawienia → Informacje o telefonie → dotknij 7 razy „Numer kompilacji”, aby włączyć opcje programisty.\n"
  "2.  Ustawienia → System → Opcje programisty → włącz „Debugowanie USB”.\n"
  "3.  Po podłączeniu kabla wybierz tryb USB „Przesyłanie plików” i zaakceptuj okno „Zezwolić na debugowanie USB?” "
  "(zaznacz „Zawsze zezwalaj z tego komputera”).",
  "Connect the phone with a USB cable (it must support data) and enable USB debugging:\n\n"
  "1.  Settings → About phone → tap “Build number” 7 times to enable Developer options.\n"
  "2.  Settings → System → Developer options → turn on “USB debugging”.\n"
  "3.  After connecting the cable choose the USB mode “File transfer” and accept the “Allow USB debugging?” prompt "
  "(tick “Always allow from this computer”).")
_("instr_video", "Obejrzyj poradnik:", "Watch the tutorial:")
_("instr_wifi_title", "Debugowanie przez Wi-Fi (Android 11+)", "Debugging over Wi-Fi (Android 11+)")
_("st_nodev_wifi",
  "Opcje programisty → „Debugowanie bezprzewodowe”, następnie użyj przycisku „Wi-Fi…” powyżej.",
  "Developer options → “Wireless debugging”, then use the “Wi-Fi…” button above.")
_("st_unauth_title", "Wymagana akceptacja na urządzeniu", "Approval required on the device")
_("st_unauth_detail",
  "Odblokuj telefon i zaakceptuj okno „Zezwolić na debugowanie USB?”. Zaznacz „Zawsze zezwalaj z tego komputera”, "
  "aby nie powtarzać tego przy każdym połączeniu. Jeśli okno się nie pojawia: odłącz i podłącz kabel albo w Opcjach "
  "programisty użyj „Odwołaj autoryzacje debugowania USB”.",
  "Unlock the phone and accept the “Allow USB debugging?” prompt. Tick “Always allow from this computer” so you are "
  "not asked every time. If the prompt does not appear: replug the cable or use “Revoke USB debugging authorizations” "
  "in Developer options.")
_("st_offline_title", "Urządzenie jest offline", "Device is offline")
_("st_offline_detail",
  "Odłącz i ponownie podłącz kabel USB, a jeśli to nie pomoże, wyłącz i włącz debugowanie USB na telefonie.",
  "Replug the USB cable; if that does not help, turn USB debugging off and on again on the phone.")
_("st_perm_title", "Brak uprawnień do urządzenia", "No permission to access the device")
_("st_perm_detail",
  "Sprawdź kabel, tryb USB telefonu i (na Linuksie) reguły udev dla urządzeń Android.",
  "Check the cable, the phone's USB mode and (on Linux) the udev rules for Android devices.")
_("st_other_title", "Stan urządzenia: {state}", "Device state: {state}")
_("st_ready_title", "Połączono: {name}", "Connected: {name}")
_("st_ready_detail", "Android {release} (API {sdk}) · {transport} · {serial}", "Android {release} (API {sdk}) · {transport} · {serial}")
_("transport_usb", "USB", "USB")
_("transport_wifi", "Wi-Fi", "Wi-Fi")
_("wifi_on", "Debugowanie Wi-Fi: włączone (adres {ip}).", "Wi-Fi debugging: enabled (address {ip}).")
_("wifi_on_noip", "Debugowanie Wi-Fi: włączone.", "Wi-Fi debugging: enabled.")
_("wifi_possible",
  "Debugowanie Wi-Fi: urządzenie jest w sieci ({ip}) – użyj „Wi-Fi…”, aby połączyć się bezprzewodowo.",
  "Wi-Fi debugging: the device is on the network ({ip}) – use “Wi-Fi…” to connect wirelessly.")
_("wifi_none", "Debugowanie Wi-Fi: telefon nie jest połączony z siecią Wi-Fi.", "Wi-Fi debugging: the phone is not connected to a Wi-Fi network.")
_("device_label", "Urządzenie:", "Device:")

# --- kopia: pozycje -------------------------------------------------------
_("item_data", "Dane użytkownika", "User data")
_("item_settings", "Ustawienia", "Settings")
_("item_colors", "Kolory mapy", "Map colors")
_("item_routes", "Trasy", "Routes")
_("item_trase", "Ślady GPS", "GPS tracks")
_("item_sound", "Lektorzy", "Voices")
_("item_maps", "Mapy", "Maps")
_("item_license", "Licencja", "License")
_("size_missing", "brak", "missing")
_("size_scanning", "…", "…")

_("grp_backup", "Co skopiować", "What to copy")
_("grp_dest", "Miejsce zapisu", "Save location")
_("grp_progress", "Postęp", "Progress")
_("rb_all", "Wszystko (cały katalog AutoMapa)", "Everything (the whole AutoMapa folder)")
_("rb_selected", "Wybrane pozycje:", "Selected items:")
_("lbl_total_extra", "Dane aplikacji w pamięci Android (Android/data): {size}", "App data in Android storage (Android/data): {size}")
_("chk_extra", "Dołącz dane aplikacji z pamięci Android (jeśli dostępne)", "Include app data from Android storage (if available)")
_("extra_hint",
  "Dotyczy „Wszystko” i „Dane użytkownika”. Kopiowany jest katalog Android/data/pl.aqurat.automapa (pamięć podręczna) oraz "
  "– tylko dla aplikacji debugowalnych – prywatne dane (run-as). Android często blokuje dostęp do tych danych; brak dostępu nie przerywa kopii.",
  "Applies to “Everything” and “User data”. Copies Android/data/pl.aqurat.automapa (cache) and – for debuggable apps "
  "only – private data (run-as). Android often blocks access to this data; missing access does not abort the backup.")
_("lbl_dest", "Folder docelowy:", "Destination folder:")
_("lbl_format", "Format archiwum: {fmt} (zmiana w Ustawieniach)", "Archive format: {fmt} (change in Settings)")
_("btn_backup", "Utwórz kopię", "Create backup")
_("btn_rescan", "Odśwież rozmiary", "Refresh sizes")

# --- przywracanie ---------------------------------------------------------
_("grp_restore", "Przywróć kopię", "Restore a backup")
_("lbl_archive", "Plik kopii:", "Backup file:")
_("btn_load", "Wczytaj zawartość", "Load contents")
_("restore_hint", "Wybierz plik kopii (.7z, .zip, .tar.gz, .tar.xz), aby zobaczyć jego zawartość.", "Choose a backup file (.7z, .zip, .tar.gz, .tar.xz) to see its contents.")
_("rb_r_all", "Przywróć wszystko, co jest w kopii", "Restore everything in the backup")
_("rb_r_sel", "Przywróć wybrane pozycje:", "Restore selected items:")
_("chk_r_extra", "Przywróć także dane aplikacji (Android/data)", "Also restore app data (Android/data)")
_("chk_replace", "Zastąp istniejące katalogi (usuń przed przywróceniem)", "Replace existing folders (delete before restoring)")
_("btn_restore", "Przywróć", "Restore")
_("content_summary", "Zawartość kopii – razem: {size}", "Backup contents – total: {size}")
_("content_others", "Inne pozycje: {names}", "Other entries: {names}")
_("content_extra", "Dane aplikacji w kopii: {what}", "App data in backup: {what}")
_("content_empty", "W archiwum nie znaleziono danych AutoMapa.", "No AutoMapa data was found in the archive.")

# --- postęp i komunikaty --------------------------------------------------
_("st_idle", "Gotowe.", "Ready.")
_("p_scanning", "Sprawdzanie zawartości urządzenia…", "Checking device contents…")
_("p_pull", "Kopiowanie z urządzenia: {name} ({done} / {total})", "Copying from device: {name} ({done} / {total})")
_("p_archive", "Pakowanie: {name}", "Archiving: {name}")
_("p_extract", "Rozpakowywanie archiwum…", "Extracting archive…")
_("p_push", "Wysyłanie na urządzenie: {name} ({n}/{count})", "Sending to device: {name} ({n}/{count})")
_("p_done", "Zakończono.", "Done.")
_("p_loading", "Wczytywanie archiwum…", "Reading archive…")
_("log_pull", "Kopiowanie z urządzenia: {name}", "Copying from device: {name}")
_("log_item_missing", "Pominięto – brak na urządzeniu: {name}", "Skipped – not on the device: {name}")
_("log_archiving", "Pakowanie ({fmt})…", "Archiving ({fmt})…")
_("log_archive_done", "Utworzono archiwum: {path} ({size})", "Archive created: {path} ({size})")
_("log_extra_data", "Próba kopiowania Android/data…", "Trying to copy Android/data…")
_("log_extra_data_fail", "Android/data niedostępne ({why}).", "Android/data is not accessible ({why}).")
_("log_extra_private", "Próba kopiowania prywatnych danych aplikacji (run-as)…", "Trying to copy private app data (run-as)…")
_("log_extra_private_fail", "Prywatne dane niedostępne (aplikacja nie jest debugowalna).", "Private data is not accessible (the app is not debuggable).")
_("log_extracting", "Rozpakowywanie kopii…", "Extracting backup…")
_("log_force_stop", "Zatrzymywanie aplikacji AutoMapa na urządzeniu…", "Stopping AutoMapa on the device…")
_("log_push", "Wysyłanie: {name}", "Sending: {name}")
_("log_restore_extra_data", "Przywracanie Android/data…", "Restoring Android/data…")
_("log_restore_private", "Przywracanie prywatnych danych (run-as)…", "Restoring private data (run-as)…")
_("log_restore_extra_fail", "Nie udało się przywrócić danych dodatkowych: {why}", "Could not restore the extra data: {why}")
_("sysprefs_note", "Uwaga: ustawienia, które AutoMapa zapisuje w systemie Android (SharedPreferences), nie są objęte kopią zapasową – Android nie udostępnia ich przez ADB. Są one osobne dla każdego użytkownika Androida, więc po przywróceniu część ustawień może się różnić.", "Note: settings that AutoMapa stores in the Android system (SharedPreferences) are not part of the backup – Android does not expose them over ADB. They are separate for each Android user, so some settings may differ after a restore.")
_("err_disconnected", "Operacja przerwana. Urządzenie zostało rozłączone. Podłącz je ponownie i spróbuj jeszcze raz.", "Operation aborted. The device was disconnected. Reconnect it and try again.")
_("log_cancelled", "Operacja anulowana.", "Operation cancelled.")
_("log_failed", "Błąd: {err}", "Error: {err}")
_("op_backup", "Tworzenie kopii…", "Creating backup…")
_("op_restore", "Przywracanie…", "Restoring…")
_("done_backup", "Kopia została utworzona:\n{path}\n\nRozmiar: {size}", "The backup has been created:\n{path}\n\nSize: {size}")
_("done_restore", "Przywrócono pozycji: {n}.", "Items restored: {n}.")
_("err_no_dir", "Na urządzeniu nie ma katalogu {path}.", "The folder {path} does not exist on the device.")
_("err_nothing", "Brak pozycji do wykonania operacji.", "Nothing to process.")
_("err_space", "Za mało miejsca na dysku: potrzeba ok. {need}, wolne {free}.", "Not enough disk space: about {need} needed, {free} free.")
_("err_pull_failed", "Nie udało się skopiować: {name}.", "Could not copy: {name}.")
_("err_bad_archive", "Archiwum ma nieoczekiwaną strukturę.", "The archive has an unexpected structure.")
_("err_no_device", "Brak gotowego urządzenia. Podłącz telefon i zaakceptuj debugowanie.", "No ready device. Connect the phone and accept debugging.")
_("err_no_dest", "Wybierz folder docelowy.", "Choose a destination folder.")
_("err_no_items", "Zaznacz co najmniej jedną pozycję.", "Select at least one item.")
_("err_no_file", "Wybierz istniejący plik kopii.", "Choose an existing backup file.")
_("err_busy", "Poczekaj na zakończenie bieżącej operacji.", "Wait for the current operation to finish.")
_("confirm_restore",
  "Przywrócić dane na urządzenie {name}?\n\nPozycje: {items}\n{replace}\nAplikacja AutoMapa zostanie zatrzymana.",
  "Restore data to the device {name}?\n\nItems: {items}\n{replace}\nThe AutoMapa app will be stopped.")
_("confirm_replace_yes", "Istniejące katalogi zostaną USUNIĘTE i zastąpione.", "Existing folders will be DELETED and replaced.")
_("confirm_replace_no", "Istniejące pliki zostaną nadpisane (reszta zostanie zachowana).", "Existing files will be overwritten (the rest is kept).")
_("all_items", "wszystko z kopii", "everything in the backup")
_("confirm_close", "Trwa operacja. Zamknąć aplikację i ją przerwać?", "An operation is in progress. Close the app and abort it?")
_("confirm_close_adb",
  "Czy wyłączyć również serwer adb?\n\nTak – zamknij aplikację i wyłącz adb (zerwie to połączenia, także Wi-Fi).\n"
  "Nie – zamknij aplikację, adb zostanie uruchomiony.\nAnuluj – nie zamykaj aplikacji.",
  "Also shut down the adb server?\n\nYes – close the app and shut down adb (this drops connections, Wi-Fi ones too).\n"
  "No – close the app and leave adb running.\nCancel – do not close the app.")

# --- Wi-Fi ----------------------------------------------------------------
_("wifi_title", "Debugowanie przez Wi-Fi", "Debugging over Wi-Fi")
_("wifi_usb_head", "1. Włącz przez USB (dowolny Android)", "1. Enable via USB (any Android)")
_("wifi_usb_intro",
  "Gdy telefon jest podłączony kablem i autoryzowany, aplikacja przełączy go w tryb TCP/IP i połączy się przez Wi-Fi. "
  "Telefon i komputer muszą być w tej samej sieci.",
  "While the phone is connected by cable and authorized, the app switches it to TCP/IP mode and connects over Wi-Fi. "
  "The phone and the computer must be on the same network.")
_("wifi_usb_none", "Brak urządzenia podłączonego kablem USB.", "No device connected by USB cable.")
_("wifi_usb_ip", "Adres IP telefonu: {ip}", "Phone IP address: {ip}")
_("wifi_usb_noip", "Telefon nie ma adresu Wi-Fi – połącz go z siecią.", "The phone has no Wi-Fi address – connect it to a network.")
_("wifi_port", "Port:", "Port:")
_("wifi_enable", "Włącz i połącz", "Enable and connect")
_("wifi_conn_head", "2. Połącz z adresem (Debugowanie bezprzewodowe)", "2. Connect to an address (Wireless debugging)")
_("wifi_conn_hint", "Adres IP i port widać w Opcje programisty → Debugowanie bezprzewodowe.", "The IP address and port are shown in Developer options → Wireless debugging.")
_("wifi_connect", "Połącz", "Connect")
_("wifi_disconnect", "Rozłącz", "Disconnect")
_("wifi_pair_head", "3. Sparuj (Android 11+, jednorazowo)", "3. Pair (Android 11+, one time)")
_("wifi_pair_hint", "W „Debugowanie bezprzewodowe” wybierz „Sparuj urządzenie za pomocą kodu” i wpisz adres oraz kod.", "In “Wireless debugging” choose “Pair device with pairing code” and enter the address and code.")
_("wifi_pair_addr", "Adres parowania (IP:port):", "Pairing address (IP:port):")
_("wifi_pair_code", "Kod:", "Code:")
_("wifi_pair", "Sparuj", "Pair")
_("wifi_working", "Trwa wykonywanie…", "Working…")
_("wifi_need_addr", "Podaj adres w formacie IP:port.", "Enter an address as IP:port.")
_("wifi_qr_head", "4. Sparuj kodem QR (Android 11+, jednorazowo)", "4. Pair with a QR code (Android 11+, one time)")
_("wifi_qr_hint",
  "Szybsza alternatywa dla ręcznego wpisywania adresu i kodu. Telefon i komputer muszą być w tej samej sieci Wi-Fi.",
  "A faster alternative to typing the address and code. The phone and the computer must be on the same Wi-Fi network.")
_("wifi_qr_show", "Pokaż kod QR…", "Show QR code…")
_("wifi_qr_title", "Parowanie kodem QR", "Pairing with a QR code")
_("wifi_qr_steps",
  "Na telefonie: Opcje programisty → Debugowanie bezprzewodowe → „Sparuj urządzenie za pomocą kodu QR” "
  "i zeskanuj poniższy kod.",
  "On the phone: Developer options → Wireless debugging → “Pair device with QR code” and scan the code below.")
_("wifi_qr_waiting", "Oczekiwanie na zeskanowanie kodu…", "Waiting for the code to be scanned…")
_("wifi_qr_pairing", "Kod zeskanowany – trwa parowanie i łączenie…", "Code scanned – pairing and connecting…")
_("wifi_qr_timeout",
  "Nie wykryto telefonu w ciągu 2 minut. Sprawdź, czy telefon jest w tej samej sieci Wi-Fi, i spróbuj ponownie.",
  "The phone was not detected within 2 minutes. Check that it is on the same Wi-Fi network and try again.")
_("wifi_qr_noconnect",
  "Sparowano, ale nie udało się automatycznie połączyć. Użyj sekcji 2 z adresem IP i portem widocznym w „Debugowanie bezprzewodowe”.",
  "Paired, but the automatic connection failed. Use section 2 with the IP address and port shown in “Wireless debugging”.")
_("wifi_qr_failed", "Parowanie nie powiodło się.", "Pairing failed.")

# --- komunikaty adb (okno Wi-Fi) -------------------------------------------
_("adbmsg_connected", "Połączono z {addr}.", "Connected to {addr}.")
_("adbmsg_already", "Urządzenie jest już połączone: {addr}.", "The device is already connected: {addr}.")
_("adbmsg_disconnected", "Rozłączono: {addr}.", "Disconnected: {addr}.")
_("adbmsg_disconnected_all", "Rozłączono wszystkie urządzenia połączone przez sieć.", "Disconnected all network devices.")
_("adbmsg_no_such_device", "Brak urządzenia o adresie {addr} (nie jest połączone).", "No device at {addr} (not connected).")
_("adbmsg_connect_failed", "Nie udało się połączyć z {addr}.{reason}", "Could not connect to {addr}.{reason}")
_("adbmsg_reason", "Powód: {reason}", "Reason: {reason}")
_("adbmsg_auth", "Urządzenie {addr} odrzuciło połączenie – najpierw je sparuj (Android 11+) albo zaakceptuj okno debugowania na telefonie.",
  "The device {addr} rejected the connection – pair it first (Android 11+) or accept the debugging prompt on the phone.")
_("adbmsg_paired", "Sparowano z {addr}.", "Paired with {addr}.")
_("adbmsg_pair_wrong", "Parowanie nie powiodło się: nieprawidłowy kod parowania albo połączenie zostało przerwane.",
  "Pairing failed: wrong pairing code or the connection was dropped.")
_("adbmsg_pair_failed", "Parowanie nie powiodło się.{reason}", "Pairing failed.{reason}")
_("adbmsg_tcpip", "Telefon przełączony w tryb TCP/IP (port {port}).", "The phone was switched to TCP/IP mode (port {port}).")
_("adbmsg_unauthorized", "Urządzenie nie jest autoryzowane – zaakceptuj okno na telefonie („Zawsze zezwalaj”).",
  "The device is not authorized – accept the prompt on the phone (“Always allow”).")
_("adbmsg_offline", "Urządzenie jest offline.", "The device is offline.")
_("adbmsg_no_devices", "Nie wykryto żadnego urządzenia.", "No device was detected.")
_("adbmsg_many_devices", "Wykryto kilka urządzeń – wybierz jedno.", "Several devices were detected – choose one.")

# --- stopka: bieżąca operacja ----------------------------------------------
_("footer_cancel", "Anuluj", "Cancel")

# --- wyłączanie debugowania -----------------------------------------------
_("dis_title", "Wyłącz debugowanie na urządzeniu", "Turn off debugging on the device")
_("dis_intro",
  "Zmiana jest wykonywana przez ADB. Po wyłączeniu debugowania USB połączenie z komputerem zostanie utracone – "
  "aby je przywrócić, trzeba ponownie włączyć debugowanie w telefonie.",
  "The change is made through ADB. After USB debugging is turned off the connection is lost – to restore it you "
  "must enable debugging again on the phone.")
_("dis_wifi", "Wyłącz debugowanie bezprzewodowe (Wi-Fi)", "Turn off wireless (Wi-Fi) debugging")
_("dis_dev", "Wyłącz opcje programisty", "Turn off Developer options")
_("dis_usb", "Wyłącz debugowanie USB", "Turn off USB debugging")
_("dis_run", "Wyłącz", "Turn off")
_("dis_done", "Zastosowano:\n{lines}", "Applied:\n{lines}")
_("dis_none", "Zaznacz co najmniej jedną opcję.", "Select at least one option.")
_("dis_fail", "{name}: błąd {err}", "{name}: error {err}")
_("dis_ok", "{name}: wyłączono", "{name}: turned off")

# --- ustawienia -----------------------------------------------------------
_("grp_appearance", "Wygląd", "Appearance")
_("lbl_language", "Język:", "Language:")
_("lbl_theme", "Motyw:", "Theme:")
_("opt_system", "Systemowy", "System")
_("opt_pl", "Polski", "Polski")
_("opt_en", "English", "English")
_("theme_light", "Jasny", "Light")
_("theme_dark", "Ciemny", "Dark")
_("grp_archive", "Kopia zapasowa", "Backup")
_("set_language_desc", "Język interfejsu aplikacji", "Language of the app interface")
_("set_theme_desc", "Wygląd okna aplikacji", "Appearance of the app window")
_("set_format_desc", "Format archiwum tworzonej kopii zapasowej", "Archive format of the created backup")

# --- instalacja APK -------------------------------------------------------
_("inst_official_text", "Oficjalny plik instalacyjny programu AutoMapa (APK) znajduje się na stronie:",
  "The official AutoMapa installation file (APK) is available at:")
_("inst_older_text", "Starsze wersje są dostępne na stronie:", "Older versions are available at:")
_("inst_older_warning",
  "Uwaga: po zainstalowaniu starszej wersji może nie być dostępna możliwość pobrania mapy z poziomu aplikacji.",
  "Note: after installing an older version, downloading a map from within the app may not be available.")
_("inst_apk", "Plik instalacyjny (APK):", "Installation file (APK):")
_("inst_choose", "Wybierz plik APK, aby go zainstalować na urządzeniu.", "Choose an APK file to install it on the device.")
_("inst_file_info", "{name} · {size}", "{name} · {size}")
_("inst_command", "Polecenie: {cmd}", "Command: {cmd}")
_("inst_overwrite",
  "Zainstalowana wersja zostanie nadpisana (dozwolone także obniżenie wersji); dane aplikacji pozostają na urządzeniu.",
  "The installed version will be overwritten (downgrades are allowed too); app data stays on the device.")
_("btn_install", "Zainstaluj", "Install")
_("op_install", "Instalowanie…", "Installing…")
_("p_install", "Instalowanie: {name}", "Installing: {name}")
_("done_install", "Instalacja zakończona powodzeniem.", "Installation completed successfully.")
_("err_apk", "Wybierz istniejący plik z rozszerzeniem .apk.", "Choose an existing file with the .apk extension.")
_("err_install", "Instalacja nie powiodła się:\n{out}", "Installation failed:\n{out}")
_("confirm_install", "Zainstalować {name} na urządzeniu {dev}?\n\nIstniejąca wersja AutoMapy zostanie nadpisana.",
  "Install {name} on the device {dev}?\n\nThe existing version of the app will be overwritten.")
_("log_install_user", "Instalacja dla bieżącego użytkownika Androida (ID {user}).",
  "Installing for the current Android user (ID {user}).")
_("log_install_existing", "Aplikacja nie jest widoczna dla użytkownika {user} – dodaję ją (pm install-existing).",
  "The app is not visible to user {user} – adding it (pm install-existing).")
_("err_install_not_visible",
  "Pakiet został zainstalowany, ale nie jest dostępny dla bieżącego użytkownika Androida (ID {user}), więc nie pojawi się na liście aplikacji. "
  "Sprawdź w Ustawieniach telefonu, czy nie ma ograniczeń instalacji aplikacji (konta, profil służbowy).",
  "The package was installed but is not available to the current Android user (ID {user}), so it will not appear in the app list. "
  "Check the phone settings for app installation restrictions (accounts, work profile).")
_("inst_hint_signature",
  "Podpis tej wersji różni się od zainstalowanej. Aby ją zainstalować, trzeba najpierw odinstalować obecną AutoMapę "
  "(dane w pamięci urządzenia w katalogu Android/obb mogą zostać usunięte – zrób kopię zapasową).",
  "This version is signed differently from the installed one. To install it you must first uninstall the current app "
  "(data in Android/obb may be deleted – make a backup first).")
_("inst_hint_downgrade", "System nie zezwala na obniżenie wersji tej aplikacji.", "The system does not allow downgrading this app.")
_("confirm_reinstall",
  "Android nie pozwala zainstalować starszej wersji nad nowszą ({name}).\n\nMożna odinstalować obecną wersję AutoMapy (z zachowaniem jej danych, jeśli system na to pozwala) i zainstalować wybraną. System może przy tym usunąć folder Android/obb z mapami i danymi użytkownika – najpierw zrób kopię zapasową (Kopia zapasowa → Utwórz).\n\nOdinstalować obecną wersję i zainstalować starszą?",
  "Android does not allow installing an older version over a newer one ({name}).\n\nYou can uninstall the current AutoMapa (keeping its data if the system allows it) and install the selected version. The system may also delete the Android/obb folder with your maps and user data – make a backup first (Backup → Create).\n\nUninstall the current version and install the older one?")
_("op_reinstall", "Odinstalowywanie i instalowanie starszej wersji…", "Uninstalling and installing the older version…")
_("p_uninstall", "Odinstalowywanie obecnej wersji…", "Uninstalling the current version…")
_("log_uninstall", "Odinstalowywanie obecnej wersji z zachowaniem danych (użytkownik {user}).", "Uninstalling the current version, keeping its data (user {user}).")
_("err_uninstall", "Nie udało się odinstalować obecnej wersji:\n{out}", "Could not uninstall the current version:\n{out}")
_("err_reinstall_failed", "Obecna wersja została odinstalowana, ale instalacja wybranego pliku się nie powiodła:\n{err}\n\nZainstaluj AutoMapę ponownie (np. z automapa.pl), a potem przywróć dane z kopii zapasowej.", "The current version was uninstalled, but installing the selected file failed:\n{err}\n\nInstall AutoMapa again (e.g. from automapa.pl) and restore your data from the backup.")
_("inst_hint_storage", "Brak miejsca w pamięci urządzenia.", "Not enough storage on the device.")
_("inst_hint_parse", "Plik APK jest uszkodzony lub niepełny.", "The APK file is damaged or incomplete.")
_("inst_hint_sdk", "Ta wersja wymaga nowszego Androida.", "This version requires a newer Android.")
_("inst_hint_restricted", "Instalacja przez USB jest zablokowana na telefonie – włącz „Zezwalaj na instalację przez USB” w Opcjach programisty.",
  "Installation over USB is blocked on the phone – enable “Install via USB” in Developer options.")
_("lbl_arch_format", "Format archiwum:", "Archive format:")
_("fmt_auto", "Automatycznie ({fmt})", "Automatic ({fmt})")
_("grp_adb", "ADB", "ADB")
_("lbl_adb_path", "Używany adb:", "adb in use:")
_("adb_not_found", "(nie znaleziono)", "(not found)")
_("err_busy_settings", "Zmiany wyglądu są możliwe po zakończeniu operacji.", "Appearance changes are possible once the operation finishes.")


# --- nawigacja: podstrony, O programie ------------------------------------
_("nav_install_prog", "Program", "App")
_("nav_install_maps", "Mapy", "Maps")
_("nav_about", "O programie", "About")

# --- Ulubione: konwerter .fav -> .fav.xml ---------------------------------
_("nav_favorites", "Punkty ulubione", "Favorite points")
_("nav_favorites_convert", "Konwertuj", "Convert")
_("page_convert", "Konwersja ulubionych", "Convert favorites")
_("fav_intro",
  "Konwertuje plik ulubionych w starym formacie .fav (zwykle default.fav) na format .fav.xml "
  "(zawsze default.fav.xml), którego używa nowa wersja AutoMapy.",
  "Converts a favorites file in the old .fav format (usually default.fav) to the .fav.xml format "
  "(always default.fav.xml) used by the new version of AutoMapa.")
_("fav_src", "Plik .fav", ".fav file")
_("fav_dest", "Plik wynikowy .fav.xml", "Output .fav.xml file")
_("fav_choose", "Wybierz plik .fav.", "Choose a .fav file.")
_("fav_info_ok", "{name}: liczba punktów ulubionych: {n}.", "{name}: number of favorite points: {n}.")
_("fav_info_bad", "Nie można odczytać pliku: {err}", "The file cannot be read: {err}")
_("fav_filetype", "Ulubione AutoMapy (.fav)", "AutoMapa favorites (.fav)")
_("fav_xml_filetype", "Ulubione AutoMapy (.fav.xml)", "AutoMapa favorites (.fav.xml)")
_("btn_convert", "Konwertuj", "Convert")
_("fav_err_src", "Wybierz istniejący plik .fav.", "Choose an existing .fav file.")
_("fav_err_dest", "Podaj ścieżkę pliku wynikowego.", "Enter the output file path.")
_("fav_confirm_overwrite", "Plik już istnieje i zostanie zastąpiony:\n{path}\n\nKontynuować?",
  "The file already exists and will be replaced:\n{path}\n\nContinue?")
_("fav_dev_offer",
  "Aplikacja jest połączona z urządzeniem: {dev}.\n\nCzy zaktualizować plik default.fav.xml na urządzeniu?\n{path}\n\n"
  "Punkty z nowego pliku zostaną scalone z obecnymi (punkty, które są tylko na urządzeniu, zostaną zachowane). "
  "Jeśli pliku na urządzeniu nie ma albo nie da się go scalić, nowy plik nadpisze obecny. "
  "Na czas kopiowania aplikacja AutoMapa zostanie zatrzymana.",
  "The app is connected to the device: {dev}.\n\nUpdate default.fav.xml on the device?\n{path}\n\n"
  "Points from the new file will be merged with the existing ones (points that exist only on the device are kept). "
  "If the file does not exist on the device or cannot be merged, the new file will overwrite the current one. "
  "AutoMapa will be stopped while the file is copied.")
_("fav_dev_overwrite_core",
  "Na urządzeniu istnieją już pozycje: {names}.\n\nCzy nadpisać je pozycjami z nowego pliku?\n\n"
  "Tak – nadpisz.\nNie – zachowaj obecne pozycje z urządzenia.",
  "These entries already exist on the device: {names}.\n\nOverwrite them with the entries from the new file?\n\n"
  "Yes – overwrite.\nNo – keep the current entries from the device.")
_("nav_favorites_edit", "Edytuj", "Edit")
_("page_edit", "Edycja ulubionych", "Edit favorites")
_("edit_intro",
  "Wczytaj plik default.fav.xml z urządzenia, z komputera albo z kopii zapasowej, a potem edytuj punkty ulubione "
  "w tabeli i zapisz plik, wyślij go na urządzenie albo wyeksportuj do CSV.",
  "Load default.fav.xml from the device, from the computer or from a backup, then edit the favorite points in the "
  "table and save the file, send it to the device or export it to CSV.")
_("edit_load_head", "Wczytaj plik default.fav.xml", "Load default.fav.xml")
_("btn_edit_device", "Z urządzenia", "From device")
_("btn_edit_file", "Z pliku…", "From file…")
_("btn_edit_backup", "Z kopii zapasowej…", "From backup…")
_("edit_status_none", "Nie wczytano jeszcze żadnego pliku.", "No file has been loaded yet.")
_("edit_status", "Źródło: {src}\nLiczba punktów: {n}{dirty}", "Source: {src}\nNumber of points: {n}{dirty}")
_("edit_dirty", "  (są niezapisane zmiany)", "  (there are unsaved changes)")
_("edit_src_device", "pamięć wewnętrzna urządzenia ({dev})", "internal storage of the device ({dev})")
_("edit_hint",
  "Kliknij dwukrotnie komórkę, aby ją edytować. Nazwę typu i kolekcję wybierasz z listy. "
  "Współrzędne: szerokość, długość geograficzna (np. 52.1953, 20.694261).",
  "Double-click a cell to edit it. Choose the type name and the collection from the list. "
  "Coordinates: latitude, longitude (e.g. 52.1953, 20.694261).")
_("edit_col_name", "Nazwa", "Name")
_("edit_col_desc", "Opis", "Description")
_("edit_col_addr", "Adres", "Address")
_("edit_col_coords", "Współrzędne geograficzne", "Coordinates")
_("edit_col_type", "Nazwa typu", "Type name")
_("edit_col_coll", "Kolekcja", "Collection")
_("csv_type_id", "Typ ID", "Type ID")
_("csv_type_name", "Typ nazwa", "Type name")
_("tip_map_sel", "Pokaż zaznaczone punkty na mapie", "Show the selected points on the map")
_("btn_edit_map", "Mapa", "Map")
_("edit_map_title", "Punkty ulubione na mapie", "Favorite points on the map")
_("tip_export", "Eksportuj punkty do pliku CSV, GPX lub KML", "Export points to a CSV, GPX or KML file")
_("edit_map_none", "Brak punktów ze współrzędnymi do pokazania na mapie.", "There are no points with coordinates to show on the map.")
_("edit_map_skipped", "Pominięto punkty bez współrzędnych: {n}.", "Points without coordinates were skipped: {n}.")
_("edit_map_count", "Punkty na mapie: {n}.", "Points on the map: {n}.")
_("btn_map_browser", "Otwórz w przeglądarce", "Open in browser")
_("map_searching", "Szukanie…", "Searching…")
_("map_full", "Pełny ekran", "Full screen")
_("map_full_exit", "Zamknij pełny ekran", "Exit full screen")
_("map_search_hint","Szukaj adresu lub punktu ulubionego", "Search for an address or a favorite point")
_("map_sec_fav", "Punkty ulubione", "Favorite points")
_("map_sec_addr", "Adresy", "Addresses")
_("map_search_offline", "Nie udało się wyszukać adresu (sprawdź połączenie z internetem).",
  "The address search failed (check your internet connection).")
_("map_legend_title", "Kolekcje", "Collections")
_("edit_export_title", "Ulubione punkty AutoMapy", "AutoMapa favorite points")
_("map_search_none", "Nie znaleziono takiego miejsca.", "No such place was found.")
_("map_add_btn", "Dodaj punkt", "Add point")
_("map_add_cancel", "Anuluj dodawanie", "Cancel adding")
_("map_moved", "Przeniesiono punkt „{name}”. Ctrl+Z cofa przesunięcie.", "Moved “{name}”. Ctrl+Z undoes the move.")
_("map_move_undone", "Cofnięto przesunięcie punktu „{name}”.", "Move of “{name}” undone.")
_("map_ctx_edit", "Edytuj…", "Edit…")
_("map_ctx_move", "Przesuń", "Move")
_("map_ctx_delete", "Usuń…", "Delete…")
_("map_ctx_add", "Dodaj punkt", "Add point")
_("map_ctx_add_here", "Dodaj punkt tutaj", "Add point here")
_("map_ctx_copy", "Skopiuj współrzędne", "Copy coordinates")
_("map_delete_confirm", "Usunąć punkt „{name}”?", "Delete the point “{name}”?")
_("map_deleted", "Usunięto punkt „{name}”.", "Deleted “{name}”.")
_("map_coords_copied", "Skopiowano współrzędne: {coords}", "Coordinates copied: {coords}")
_("map_move_hint", "Kliknij na mapie nowe miejsce punktu. Esc anuluje.", "Click the map to place the point. Esc cancels.")
_("edit_point_title", "Edycja punktu ulubionego", "Edit favorite point")
_("edit_save_btn", "Zapisz", "Save")
_("ctx_cut", "Wytnij", "Cut")
_("ctx_copy", "Kopiuj", "Copy")
_("ctx_paste", "Wklej", "Paste")
_("ctx_select_all", "Zaznacz wszystko", "Select all")
_("map_pick_hint", "Kliknij na mapie miejsce nowego punktu.", "Click the map to place the new point.")
_("edit_search", "Szukaj:", "Search:")
_("edit_search_hint", "Szukaj...", "Search...")
_("tip_search_clear", "Wyczyść wyszukiwanie", "Clear the search")
_("edit_shown", "Widoczne po filtrowaniu: {m} z {n}", "Shown after filtering: {m} of {n}")
_("edit_found", "Znaleziono: {m} z {n}", "Found: {m} of {n}")
_("tip_add", "Dodaj punkt", "Add a point")
_("tip_import", "Importuj punkty z pliku CSV, GPX lub KML", "Import points from a CSV, GPX or KML file")
_("edit_add_title", "Nowy punkt ulubiony", "New favorite point")
_("edit_add_name", "Nazwa", "Name")
_("edit_add_btn", "Dodaj", "Add")
_("edit_add_need_name", "Podaj nazwę punktu.", "Enter the name of the point.")
_("edit_add_hint", "Wymagane są nazwa i współrzędne geograficzne (szerokość, długość, np. 52.1953, 20.694261).",
  "The name and the coordinates (latitude, longitude, e.g. 52.1953, 20.694261) are required.")
_("edit_type_used_new",
  "Typ „{type}” jest już wykorzystany dla punktu „{point}”.\n\nCzy użyć go dla nowego punktu? Punkt „{point}” otrzyma wtedy typ „{other}”.",
  "The type “{type}” is already used by the point “{point}”.\n\nUse it for the new point? The point “{point}” will then get the type “{other}”.")
_("edit_coll_del_title", "Usuń kolekcję", "Delete collection")
_("edit_coll_del_empty", "Usunąć kolekcję „{name}”?", "Delete the collection “{name}”?")
_("edit_coll_del_warn",
  "Kolekcja „{name}” zawiera punkty ({n}). Usunięcie kolekcji usunie również te punkty.\n\n"
  "Możesz przenieść je do innej kolekcji, a dopiero potem usunąć kolekcję.",
  "The collection “{name}” contains {n} point(s). Deleting the collection will delete these points as well.\n\n"
  "You can move them to another collection first and then delete the collection.")
_("edit_coll_del_move_to", "Przenieś punkty do kolekcji:", "Move the points to the collection:")
_("edit_coll_del_btn_move", "Przenieś i usuń kolekcję", "Move and delete collection")
_("edit_coll_del_btn_all", "Usuń kolekcję i punkty", "Delete collection and points")
_("tip_delete", "Usuń zaznaczone punkty", "Delete the selected points")
_("tip_move", "Przenieś zaznaczone punkty do kolekcji", "Move the selected points to a collection")
_("tip_save_sel", "Zapisz zaznaczone punkty do pliku", "Save the selected points to a file")
_("edit_sel_count", "Zaznaczono: {n}", "Selected: {n}")
_("edit_delete_confirm", "Usunąć zaznaczone punkty ({n})?", "Delete the selected points ({n})?")
_("edit_saved_selection", "Zapisano zaznaczone punkty: {n}.\n\n{path}", "Selected points saved: {n}.\n\n{path}")
_("edit_name_locked",
  "Nazwa punktu typu „{type}” nie może być zmieniona.\n\nZmiana nazwy wymaga zmiany typu na „{other}”. "
  "Czy zmienić typ i edytować nazwę?",
  "The name of a point of the type “{type}” cannot be changed.\n\nRenaming requires changing the type to “{other}”. "
  "Change the type and edit the name?")
_("edit_merge_conflict_title", "Powtórzony typ", "Duplicate type")
_("edit_merge_conflict",
  "Typ „{type}” występuje w obu plikach dla różnych punktów:\n• obecny: „{cur}”\n• dołączany: „{new}”\n\n"
  "Którego użyć? Drugi punkt zostanie zachowany z typem „{other}”.",
  "The type “{type}” is used in both files for different points:\n• current: “{cur}”\n• added: “{new}”\n\n"
  "Which one to use? The other point is kept with the type “{other}”.")
_("edit_use_current", "Użyj obecnego", "Use current")
_("edit_use_added", "Użyj dołączanego", "Use added")
_("edit_merged", "Dołączono punkty: {added}, zaktualizowano: {updated}.", "Points added: {added}, updated: {updated}.")
_("edit_new_coll","+ Nowa kolekcja…", "+ New collection…")
_("edit_coll_title", "Nowa kolekcja", "New collection")
_("edit_coll_prompt", "Nazwa nowej kolekcji:", "Name of the new collection:")
_("edit_coll_dup", "Kolekcja o takiej nazwie już istnieje.", "A collection with this name already exists.")
_("edit_coords_bad", "Podaj współrzędne jako szerokość i długość geograficzną, np. 52.1953, 20.694261.",
  "Enter the coordinates as latitude and longitude, e.g. 52.1953, 20.694261.")
_("edit_type_used",
  "Typ „{type}” jest już wykorzystany dla punktu „{point}”.\n\nCzy zmienić? Punkt „{point}” otrzyma wtedy typ "
  "„{other}”, a edytowany punkt typ „{type}”.",
  "The type “{type}” is already used by the point “{point}”.\n\nChange it? The point “{point}” will then get the type "
  "“{other}” and the edited point will get the type “{type}”.")
_("edit_point_unnamed", "(bez nazwy, id {id})", "(unnamed, id {id})")
_("edit_discard", "Są niezapisane zmiany. Wczytać inny plik i je utracić?",
  "There are unsaved changes. Load another file and discard them?")
_("edit_no_file_device", "Na urządzeniu nie ma pliku default.fav.xml:\n{path}",
  "There is no default.fav.xml file on the device:\n{path}")
_("edit_no_fav_backup", "W tej kopii zapasowej nie ma pliku default.fav.xml (katalog Data).",
  "This backup does not contain default.fav.xml (the Data folder).")
_("edit_err_read", "Nie można odczytać pliku: {err}", "The file cannot be read: {err}")
_("edit_load_backup", "Wczytywanie pliku z kopii zapasowej…", "Loading the file from the backup…")
_("edit_src_backup", "kopia zapasowa ({name})", "backup ({name})")
_("btn_edit_send", "Wyślij na urządzenie", "Send to device")
_("edit_send_confirm",
  "Zapisać zmieniony plik w urządzeniu: {dev}?\n{path}\n\nNowy plik nadpisze obecny. "
  "Na czas kopiowania aplikacja AutoMapa zostanie zatrzymana.",
  "Save the edited file to the device: {dev}?\n{path}\n\nThe new file will overwrite the current one. "
  "AutoMapa will be stopped while the file is copied.")
_("edit_sent", "Plik został zapisany na urządzeniu:\n{path}", "The file was saved on the device:\n{path}")
_("fav_dev_working", "Aktualizowanie pliku w urządzeniu: {dev}" + chr(10) + "{path}", "Updating the file on the device: {dev}" + chr(10) + "{path}")
_("fav_dev_title", "Aktualizacja pliku", "File update")
_("edit_sending", "Kopiowanie pliku na urządzenie…", "Copying the file to the device…")
_("edit_sent_backup", "Poprzednia wersja pliku z urządzenia została zachowana:\n{path}", "The previous version of the file from the device was saved:\n{path}")
_("edit_csv_saved", "Wyeksportowano punkty: {n}.\n\nZapisano: {path}", "Points exported: {n}.\n\nSaved: {path}")
_("edit_csv_filetype", "Plik CSV", "CSV file")
_("fav_type_unknown", "Typ {n}", "Type {n}")
_("fav_type_4", "Szkoła", "School")
_("fav_type_5", "Trening", "Training")
_("fav_type_6", "Zajęcia", "Classes")
_("fav_type_7", "Przedszkole", "Kindergarten")
_("fav_type_8", "Działka", "Plot")
_("fav_type_63", "Inne", "Other")
_("fav_type_1", "Dom", "Home")
_("fav_type_2", "Praca", "Work")
_("fav_type_3", "Samochód", "Car")
_("fav_dev_replace_note", "Obecnego pliku z urządzenia nie udało się odczytać, więc nowy plik go zastąpił.",
  "The current file on the device could not be read, so the new file replaced it.")
_("fav_dev_done", "Zaktualizowano plik na urządzeniu:\n{path}\n\nLiczba punktów w pliku: {n}.",
  "The file on the device was updated:\n{path}\n\nNumber of points in the file: {n}.")
_("fav_dev_err", "Nie udało się zaktualizować pliku na urządzeniu: {err}",
  "Could not update the file on the device: {err}")
_("fav_err_convert", "Konwersja nie powiodła się: {err}", "The conversion failed: {err}")
_("fav_done", "Przekonwertowano punkty ulubione: {n}.\n\nZapisano: {path}",
  "Favorite points converted: {n}.\n\nSaved: {path}")
_("page_prog", "Instalacja programu", "Install the app")
_("page_maps", "Wgrywanie map", "Upload maps")
_("page_about", "O programie", "About")

# --- O programie ----------------------------------------------------------
_("about_version", "Wersja aplikacji", "App version")
_("about_adb", "Wersja ADB", "ADB version")
_("about_7zip", "Wersja 7-Zip", "7-Zip version")
_("about_author", "Autor", "Author")
_("about_source", "Kod źródłowy", "Source code")
_("about_license", "Licencje", "Licenses")
_("about_license_name", "GNU AGPL v3 i licencje składników", "GNU AGPL v3 and component licenses")
_("btn_read_license", "Przeczytaj licencje", "Read the licenses")
_("about_donate",
  "Jeśli podoba Ci się to, co robię, rozważ niewielką darowiznę, aby wesprzeć dalszy rozwój:",
  "If you like what I do, please consider a small donation to support further development:")
_("about_thanks", "Dziękuję!", "Thank you!")
_("about_third",
  "Wykorzystuje: Android Debug Bridge (Google) i 7-Zip (GNU LGPL).",
  "Uses: Android Debug Bridge (Google) and 7-Zip (GNU LGPL).")
_("license_title", "Licencje", "Licenses")
_("license_missing", "Nie znaleziono pliku licencji. Tekst licencji: https://www.gnu.org/licenses/agpl-3.0.txt",
  "The license file was not found. License text: https://www.gnu.org/licenses/agpl-3.0.txt")

# --- konsola --------------------------------------------------------------
_("set_console", "Dziennik operacji", "Operation log")
_("set_map_group", "Grupuj punkty na mapie", "Group points on the map")
_("set_map_group_desc", "Nakładające się punkty w podglądzie mapy łączą się w grupę z liczbą punktów", "Overlapping points in the map preview are merged into a group showing the number of points")
_("map_tip_in", "Przybliż", "Zoom in")
_("map_tip_out", "Oddal", "Zoom out")
_("map_tip_fit", "Wyśrodkuj na widocznych punktach", "Center on visible points")
_("map_tip_collapse", "Zwiń legendę", "Collapse legend")
_("map_tip_expand", "Rozwiń legendę", "Expand legend")
_("map_tip_hide", "Ukryj punkty kolekcji", "Hide collection points")
_("map_tip_show", "Pokaż punkty kolekcji", "Show collection points")
_("set_console_desc", "Pokazuje szczegółowy przebieg operacji pod paskiem postępu", "Shows the detailed course of operations below the progress bar")
_("opt_on", "Włączony", "Enabled")
_("opt_off", "Wyłączony", "Disabled")
_("console_hide", "Ukryj dziennik", "Hide log")
_("console_show", "Pokaż dziennik", "Show log")

# --- wgrywanie map --------------------------------------------------------
_("maps_official", "Oficjalne mapy Polski i Europy są dostępne do pobrania na stronie:",
  "Official maps of Poland and Europe can be downloaded at:")
_("maps_compat_note", "Uwaga: nie każda mapa jest kompatybilna z zainstalowaną wersją programu AutoMapa. Starsza wersja programu może nie otworzyć nowszej mapy (i odwrotnie) – w razie problemów zainstaluj wersję programu odpowiednią dla mapy.", "Note: not every map is compatible with the installed version of AutoMapa. An older app version may not open a newer map (and vice versa) – if you run into problems, install the app version that matches the map.")
_("maps_link_text", "automapa.pl/nawigacja/pobierz", "automapa.pl/nawigacja/pobierz")
_("maps_file", "Plik mapy (ZIP):", "Map file (ZIP):")
_("maps_choose", "Wybierz plik ZIP z mapą, np. aAM_Polska_2609_6.1774.zip lub aAM_Europe_2609_6.1776.zip.",
  "Choose a ZIP file with the map, e.g. aAM_Polska_2609_6.1774.zip or aAM_Europe_2609_6.1776.zip.")
_("maps_zip_error", "Nie można odczytać archiwum ZIP: {err}", "Cannot read the ZIP archive: {err}")
_("maps_storage", "Nośnik instalacji", "Installation storage")
_("storage_internal", "Pamięć wewnętrzna (wolne: {free})", "Internal storage (free: {free})")
_("storage_sd", "Karta pamięci {id} (wolne: {free})", "Memory card {id} (free: {free})")
_("storage_where_internal", "Pamięć wewnętrzna", "Internal storage")
_("storage_where_sd", "Karta pamięci {id}", "Memory card {id}")
_("storage_loading", "Pamięć wewnętrzna", "Internal storage")
_("storage_no_sd", "Karta pamięci nie została wykryta lub nie jest dostępna – użyta zostanie pamięć wewnętrzna.",
  "No memory card was detected or it is not available – internal storage will be used.")
_("storage_sd_found", "Wykryto kartę pamięci – możesz ją wybrać jako nośnik.", "A memory card was detected – you can choose it as the storage.")
_("maps_dest", "Katalog docelowy", "Target folder")
_("maps_file_info", "Plików: {count} · po rozpakowaniu {size}", "Files: {count} · unpacked {size}")
_("maps_recognized", "Rozpoznano mapę: {name} (na podstawie: {source})", "Recognized map: {name} (based on: {source})")
_("maps_src_version", "pliku version.info", "version.info")
_("maps_src_files", "zawartości archiwum", "archive contents")
_("maps_src_filename", "nazwy pliku", "file name")
_("maps_not_recognized",
  "Nie rozpoznano rodzaju mapy (Polska / Europe) na podstawie pliku version.info, zawartości archiwum ani nazwy pliku. "
  "Wybierz oficjalny plik mapy ze strony automapa.pl.",
  "The map type (Polska / Europe) could not be recognized from version.info, the archive contents or the file name. "
  "Choose an official map file from automapa.pl.")
_("err_map_name", "Nie rozpoznano rodzaju mapy – nie można ustalić katalogu docelowego.",
  "The map type was not recognized – the target folder cannot be determined.")
_("maps_target", "Cel: {path}", "Target: {path}")
_("maps_target_label", "Katalog docelowy mapy:", "Map target folder:")
_("maps_replace_warn", "Jeśli katalog już istnieje, jego zawartość zostanie usunięta i zastąpiona nową.",
  "If the folder already exists, its contents will be deleted and replaced with the new ones.")
_("btn_maps_install", "Wgraj mapę", "Upload map")
_("op_maps", "Wgrywanie mapy…", "Uploading the map…")
_("p_map_extract", "Rozpakowywanie mapy…", "Extracting the map…")
_("p_map_push", "Wysyłanie mapy na urządzenie ({done} / {total})", "Sending the map to the device ({done} / {total})")
_("log_map_remove", "Usuwanie poprzedniej wersji: {path}", "Removing the previous version: {path}")
_("log_map_push", "Wysyłanie do: {path}", "Sending to: {path}")
_("log_map_done", "Wysłano {count} plików ({size}).", "Sent {count} files ({size}).")
_("done_maps", "Mapa została wgrana do:\n{path}", "The map has been uploaded to:\n{path}")
_("err_map_zip", "Wybierz istniejący plik ZIP z mapą.", "Choose an existing ZIP file with the map.")
_("err_map_empty", "Archiwum ZIP jest puste.", "The ZIP archive is empty.")
_("err_map_space_dev", "Za mało miejsca na urządzeniu: potrzeba {need}, dostępne {free}.",
  "Not enough space on the device: {need} needed, {free} available.")
_("err_map_storage", "Nie można zapisać na wybranym nośniku: {err}", "Cannot write to the selected storage: {err}")
_("err_map_verify", "Po wysłaniu na urządzeniu jest {got}, a oczekiwano {need}. Spróbuj ponownie.",
  "After sending, the device holds {got} but {need} was expected. Try again.")
_("confirm_maps",
  "Wgrać mapę {name} na urządzenie {dev}?\n\nCel: {path}\nIstniejące pliki w tym katalogu zostaną usunięte, a aplikacja AutoMapa zatrzymana.",
  "Upload the map {name} to the device {dev}?\n\nTarget: {path}\nExisting files in this folder will be deleted and the AutoMapa app stopped.")


class I18n:
    def __init__(self, language: str = "system"):
        self.set_language(language)

    def set_language(self, language: str) -> None:
        self.code = system_language() if language == "system" else language
        self._idx = 1 if self.code == "en" else 0

    @property
    def decimal_comma(self) -> bool:
        return self.code == "pl"

    def t(self, key: str, **kw) -> str:
        pair = S.get(key)
        text = pair[self._idx] if pair else key
        return text.format(**kw) if kw else text


def system_language() -> str:
    try:
        if sys.platform.startswith("win"):
            import ctypes

            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "pl" if (lang_id & 0xFF) == 0x15 else "en"
        for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
            val = os.environ.get(var, "")
            if val:
                return "pl" if val.lower().startswith("pl") else "en"
        if sys.platform == "darwin":
            import subprocess

            out = subprocess.run(
                ["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True
            ).stdout
            return "pl" if '"pl' in out else "en"
    except Exception:
        pass
    return "en"
_("edit_coll_color", "Kolor kolekcji:", "Collection color:")
_("tip_delete_collection", "Usuń kolekcję", "Delete collection")
_("tip_edit_collection", "Edytuj kolekcję", "Edit collection")
_("edit_coll_edit_title", "Edycja kolekcji", "Edit collection")
_("edit_coll_name", "Nazwa kolekcji:", "Collection name:")
_("edit_add_new", "Nowy punkt", "New point")
_("edit_add_device", "Punkty z urządzenia", "Points from the device")
_("edit_add_file", "Punkty z pliku…", "Points from a file…")
_("edit_add_backup", "Punkty z kopii…", "Points from a backup…")
_("edit_gpx_filetype", "Plik GPX", "GPX file")
_("edit_kml_filetype", "Plik KML", "KML file")
_("imp_title", "Import punktów ({fmt})", "Import points ({fmt})")
_("imp_intro",
  "Plik: {file}\nSprawdź podgląd danych i dopasuj pola AutoMapy do kolumn pliku. Potrzebne są współrzędne; "
  "gdy brakuje nazwy, użyty zostanie opis albo współrzędne.",
  "File: {file}\nCheck the data preview and match the AutoMapa fields to the columns of the file. The coordinates "
  "are required; when the name is missing, the description or the coordinates are used.")
_("imp_header_row", "Pierwszy wiersz zawiera nagłówki kolumn", "The first row contains column headers")
_("imp_preview", "Podgląd pliku (pierwsze wiersze: {n} z {total})", "File preview (first rows: {n} of {total})")
_("imp_map_head", "Dopasowanie pól", "Field mapping")
_("imp_none", "(nie importuj)", "(do not import)")
_("imp_f_name", "Nazwa", "Name")
_("imp_f_desc", "Opis", "Description")
_("imp_f_coords", "Współrzędne (jedna kolumna)", "Coordinates (one column)")
_("imp_f_lat", "Szerokość geogr.", "Latitude")
_("imp_f_lon", "Długość geogr.", "Longitude")
_("imp_f_type", "Typ (ID lub nazwa)", "Type (ID or name)")
_("imp_f_coll", "Kolekcja", "Collection")
_("imp_default_coll", "Kolekcja dla punktów bez kolekcji w pliku:", "Collection for points without one in the file:")
_("imp_skip_dups", "Pomiń duplikaty (ta sama nazwa i współrzędne)", "Skip duplicates (same name and coordinates)")
_("imp_need_coords", "Wskaż kolumnę ze współrzędnymi albo kolumny szerokości i długości geograficznej.",
  "Choose the coordinates column or the latitude and longitude columns.")
_("imp_summary",
  "Do zaimportowania: {n}. Pominięto: bez poprawnych współrzędnych {bad}, duplikaty {dup}. "
  "Typ zmieniony na „Inne” (typ już użyty): {dem}.",
  "To import: {n}. Skipped: without valid coordinates {bad}, duplicates {dup}. "
  "Type changed to “Other” (type already used): {dem}.")
_("imp_note_gpx", "Pominięto elementy tras i śladów: {n}.", "Route and track elements skipped: {n}.")
_("imp_note_kml", "Pominięto obiekty bez punktu (linie, wielokąty): {n}.", "Objects without a point (lines, polygons) skipped: {n}.")
_("imp_note_csv", "", "")
_("imp_btn", "Importuj", "Import")
_("imp_done", "Zaimportowano punkty: {n}.", "Points imported: {n}.")
_("imp_err_read", "Nie można odczytać pliku: {err}", "The file cannot be read: {err}")
_("imp_empty", "W pliku nie znaleziono punktów do zaimportowania.", "No points to import were found in the file.")
_("imp_col_fallback", "Kolumna {n}", "Column {n}")
