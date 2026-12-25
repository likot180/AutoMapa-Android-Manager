# AutoMapa Android Manager

Desktop app for managing the data of the AutoMapa Android app (`pl.aqurat.automapa`) over ADB:
backups and restores, installing the APK and uploading maps. The interface follows the look of
Windows 11 Settings (light/dark theme, rounded sections, sidebar navigation).

## New in 1.3.0

- Map: moving points (drag the selected marker or use "Move" in the menu), right-click menu, grouping of overlapping
  points, button tooltips and an on-disk tile cache.
- Text fields: Cut / Copy / Paste / Select all menu and a × button that clears the field.
- Favorites table: clicking outside a field saves the change, and a point name cannot be saved empty.

Author: Piotr Deres ([likoton.pl](https://likoton.pl)). License: GNU AGPL v3 (`LICENSE`).
Source code: https://github.com/likot180/AutoMapa-Android-Manager. Polish version: [README.pl.md](README.pl.md).

## Running

- **Windows installer:** an installer (setup program) is available for Windows.
- **Packaged build (Windows, no installation):** unzip `AutoMapaAndroidManager-<version>-windows.zip` and run `AutoMapa Android Manager.exe`. Python, adb and 7z support are included; nothing needs to be installed.
  The unsigned `.exe` may trigger SmartScreen ("More info" → "Run anyway").
- **From source:** Python 3.10+ (Tkinter ships with the standard installation; no other dependencies).
  - Windows: `run.bat` or `python main.py`
  - Linux / macOS: `./run.sh`. The app uses the bundled `tools/adb-linux` / `tools/adb-darwin` (Android SDK Platform-Tools) and falls back to `adb` from `PATH` if they are missing.

On the phone, enable USB debugging (Developer options) and accept the "Allow USB debugging" prompt (tick "Always allow" so it is not asked again).

## Tabs

- **Connection** – device status (USB and Wi-Fi), refresh, instructions for enabling USB debugging when no device is found, **Wi-Fi…** (TCP/IP mode over USB, connect by address, Android 11+ pairing by code or by scanning a QR code) and
  **Turn off debugging…** (USB debugging, developer options, wireless debugging).
- **Backup → Create** – "Everything" (the whole `/Android/obb/pl.aqurat.automapa/AutoMapa`) or selected items:
  Data, Settings, Colors, Routes, Trace (the old name Trase is recognised too), Sound, Maps, AutoMapa.lic, with sizes.
  Data is staged in a temporary folder, compressed (7z / zip / tar.gz / tar.xz) and the folder is removed.
  For "Everything" and "User data" you can also include data from Android storage
  (`Android/data/pl.aqurat.automapa` and private data through `run-as`, best effort).
- **Backup → Restore** – everything or selected items; folders are created or replaced
  ("Replace existing folders"). The app is stopped (`am force-stop`) before restoring.
- **Install → Program** – choose an APK and install it over the existing one
  (`adb install -r -t -d -f --user <ID>`). The install targets the user active on screen (`am get-current-user`),
  because without `--user` Android may install the app for another account and it would be missing from the app
  list. Afterwards the package is verified and, if needed, repaired with `pm install-existing --user <ID>`.
  If Android refuses an older version (`INSTALL_FAILED_VERSION_DOWNGRADE`), the app offers to uninstall the current version
  (`pm uninstall -k`, keeping app data) and install the selected one; make a backup first, because the system may
  remove the `Android/obb` folder.
  Links to automapa.pl (official APK) and apkpure.com (older versions; after installing those, downloading maps
  from inside the app may not work).
- **Install → Maps** – choose a map ZIP (e.g. `aAM_Polska_2609_6.1774.zip`), choose the storage (internal or a
  detected memory card) and upload to `<storage>/Android/obb/pl.aqurat.automapa/AutoMapa/Maps/<Polska|Europe>`.
  The map type is recognised automatically: by the name in `version.info`, then by archive contents (a single
  `PL.all.c` = Polska, several `XX.all.c` = Europe), finally by the ZIP file name. Missing folders are created and existing map files are deleted and replaced. Official maps: https://www.automapa.pl/nawigacja/pobierz
  (On Android `/sdcard` is the internal shared storage, not a memory card.)
- **Favorite points → Edit** – load `default.fav.xml` from the device, a file or a backup (and merge more files), edit points
  in a table (name, description, coordinates, type, collection), add points, sort, select with checkboxes, delete or move groups of points, delete collections, choose collection colors, import from CSV/GPX/KML with field mapping, export to CSV/GPX/KML, show points on a built-in OpenStreetMap map (or in the browser with Leaflet),
  send to the device (the previous device file is backed up first). The type of each point is shown as an icon in the table, in type lists and on the map.
  A cell edit is confirmed with Enter or by clicking outside the field (Esc cancels); a point name cannot be empty.
  The **Map** window ("Favorite points on the map") has a combined search (addresses via OpenStreetMap Nominatim and your favorites), adding a point
  at a found address or at a spot picked on the map (with reverse geocoding), a legend with collection filter (show/hide a collection), a button that centers the view on the visible points, a point popup, a right-click menu (edit, move, delete, add point, copy coordinates), moving a point by dragging its selected marker (Esc cancels, Ctrl+Z undoes), full-screen mode (F11 or the button) and a theme-matched title bar.
  Overlapping points are merged into a numbered group: clicking it zooms in, and points at the same spot fan out.
  Map and legend buttons have tooltips. Downloaded tiles are kept in the `tiles` subfolder of the configuration
  directory (not downloaded again for 14 days, 300 MB at most; visited places also show without a network).
- **Favorite points → Convert** – converts a favorites file in the old `.fav` format (usually `default.fav`) to `.fav.xml`
  (always `default.fav.xml`); the result is saved next to the source file by default.
- **Settings** – language (system/Polish/English), theme (system/light/dark), archive format, operation log
  on/off (off by default; when on, it is hidden by default and can be shown in the progress bar), grouping of points on the map (on by default).
  The configuration is stored in `%APPDATA%\AutoMapaManager\config.json` (Linux `~/.config`, macOS `~/Library/Application Support`).
- **About** – app, ADB and 7-Zip versions, author, licenses (one window: the app's AGPL, the list of bundled
  components and their full license texts), support links.

While an operation runs, a progress bar appears at the bottom of the window (next to Settings and About):
operation name, current message, percentage and Cancel. If the device is disconnected during an operation, the
operation is aborted with a short message instead of raw adb errors. Messages returned by adb in the Wi-Fi dialog are translated into the interface language. On exit the app asks whether to stop the adb server too.

Text fields have a right-click menu (Cut, Copy, Paste, Select all) and a × button that clears them.

## Backup archive layout

```
AutoMapa/<Colors|Data|Maps|Routes|Settings|Sound|Trace|AutoMapa.lic>
AndroidData/          (optional)
AppPrivate/run_as.tar (optional)
backup_info.json
```

## Notes

- Backups, restores and map uploads need free disk space on the computer (the temporary folder is created next to
  the archive / ZIP file).
- A running adb server prevents deleting or updating the program folder. Choose "Yes" when closing the app, or run
  `adb kill-server`.
- Turning off USB debugging disconnects the phone; it can only be turned on again on the device.
- Writing to a memory card over ADB depends on the Android version and the manufacturer; on denial the app shows an error.
- Settings that AutoMapa stores inside Android itself (SharedPreferences) are not part of the backup: Android does not expose them over ADB, and they are separate for each Android user, so some settings may differ after a restore.

## Folder contents

```
main.py, automapa_manager/   application code
tools/adb-win/               adb.exe, AdbWinApi.dll, AdbWinUsbApi.dll, NOTICE.txt (Android SDK Platform-Tools)
tools/adb-linux/             adb, lib64/, NOTICE.txt (Android SDK Platform-Tools for Linux)
tools/adb-darwin/            adb, lib64/, NOTICE.txt (Android SDK Platform-Tools for macOS)
tools/7zr.exe                7-Zip (GNU LGPL) for the 7z format
assets/                      icons and logos
LICENSE, THIRD_PARTY_NOTICES.txt, licenses/   license information
run.bat, run.sh, requirements.txt             launchers and the optional py7zr dependency
```

For the 7z format on Linux/macOS install `p7zip`/`7zz` or `pip install py7zr`; without it zip, tar.gz and tar.xz are available.

## License

GNU Affero General Public License v3.0 – full text in `LICENSE` and in the About window.
Uses Android Debug Bridge (Google; licenses in `tools/adb-*/NOTICE.txt`) and 7-Zip (GNU LGPL). Licenses of all bundled components: `THIRD_PARTY_NOTICES.txt` and the `licenses/` folder.
