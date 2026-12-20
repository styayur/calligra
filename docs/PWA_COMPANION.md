# Calligra on a desktop browser

Open [Calligra Pages](https://styayur.github.io/calligra/) in a modern browser. Chromium browsers offer installation from the app or the browser menu. On Safari, use Add to Dock when available. The downloadable Web ZIP can be served over HTTPS or localhost. Opening index.html directly from disk cannot install a service worker.

Wait until the offline font control becomes available. The service worker checks the build and restores the individual image, catalogue and licence URLs from a single verified resource bundle. A failed update leaves the active version in place. Matching cached fonts carry over after SHA-256 verification. Use **Download offline fonts** while online if you need all bundled styles after going offline. Individual fonts are otherwise fetched on demand and cached after checksum verification. Projects and the personal library stay in the current browser profile and site origin. Back up both before resetting the profile or moving between copies of the app.

When a new version is ready, save your work and close all Calligra windows. The browser activates the replacement worker when the previous version has no open windows. If a browser removes cached files to reclaim space, rebuild the offline cache while online.

## Move from the v0.8.1 Windows app

1. In the old app, save each open project with **Save project** if you can. The profile exporter also recovers its current autosaved draft.
2. Close the old app fully. Keep your original installation and user data. Use its installed executable, available from the [v0.8.1 release](https://github.com/styayur/calligra/releases/tag/v0.8.1).
3. From the new release's source directory, use Python 3.12 or 3.13 and install Playwright into a virtual environment. Use the actual path to the old installed executable.

   ```powershell
   py -3.12 -m venv .migration-venv
   .\.migration-venv\Scripts\python.exe -m pip install playwright
   .\.migration-venv\Scripts\python.exe scripts\migrate_windows_profile.py --exe "C:\Path\To\Calligraphy Studio.exe" --output "C:\Path\To\New Calligra Backup"
   ```

   The default profile is `%APPDATA%\Calligraphy Studio`. Use `--profile` if your original profile is elsewhere. The output must be a new directory. The exporter opens a temporary copy of the Calligra storage in the old renderer and exports locally. It requires no browser downloads and leaves the original profile unchanged.
4. In the new workbench, open `Calligra-legacy-project.json` (or a manually saved project) via **Open project**. Under **Materials → Back up and restore personal library**, select `Calligra-private-library.json`. The library backup includes original scans, personal glyphs, optional packs and their enabled state. Import merges matching data and rolls back if an existing identity conflicts. An export containing scans larger than the 192 MiB import limit remains in your old application.
5. Confirm the project and library before removing your old app. Keep the backup files private. They may contain unpublished original material.

## Optional local Companion

The Companion is a separate Python process for TTF/OTF/WOFF2 compilation, DOCX/ODT conversion, optional office-document PDF export, and experimental OCR. Composition, artwork PDF and PNG export, and private-library editing run in the browser and Android app.

Use Python 3.12 or 3.13 with the pinned requirements from the same source release.

On Windows, open PowerShell in the extracted source and run the launcher. It creates a dedicated virtual environment, installs dependencies for that version and starts the service in the same window. Subsequent launches reuse the environment.

```powershell
.\scripts\start_companion.ps1
```

The equivalent manual Windows setup is:

```powershell
py -3.12 -m venv .companion-venv
.\.companion-venv\Scripts\python.exe -m pip install -r apps/api/requirements-companion.txt
.\.companion-venv\Scripts\python.exe -I apps/api/launch_companion.py
```

```sh
python3 -m venv .companion-venv
.companion-venv/bin/python -m pip install -r apps/api/requirements-companion.txt
.companion-venv/bin/python -I apps/api/launch_companion.py
```

Paste the terminal's connection code into the Font, Document, or Materials workspace. Allow the local network prompt if your browser requests access to the local Companion. The code is scoped to the browser session. Stop the Companion with Ctrl+C, or use **Disconnect** to clear the code from the tab. A new process prints a new code. Keep the code private. For locally hosted Web ZIPs set an exact web origin such as `--origin http://127.0.0.1:8008`. The default authorized origin is the official Pages origin.

Use `--port 8766` if the default port is occupied. Office-document PDF needs the selected font installed and a local LibreOffice executable (supply it with `--libreoffice`). Experimental OCR needs its separately installed dependencies and explicitly selected model folder (`--ocr-model-dir`). Its suggestions require manual verification. If the browser blocks access to localhost from the public site, serve the Web ZIP on localhost and authorize its exact loopback origin when starting the Companion.

## Local document processing

The browser reads the selected files and previews the selected font with FontFace. Both formats package their content as ZIP/XML, so a small browser-only converter could handle a constrained subset. A safe implementation would need the same archive expansion and XML limits, style inheritance, font coverage and unchanged-part checks as the Companion. v0.11.0 keeps DOCX/ODT rewriting and validation in the local service.

The output refers to the chosen family by name. Install that font where you open the file. Bundled families can be downloaded with their licences from the analysis panel. Complex paragraphs are reported and preserved. Pagination is recalculated by the office application. Body-only filtering requires the v0.11.0 service. The PWA shows the connection controls and cannot start system processes.
