# Batch File Toolkit

**Batch File Toolkit** is a fast, lightweight, **100% offline** Windows desktop & command-line utility for everyday file cleanup and bulk file management. No internet connection, no accounts, no API keys, and no subscriptions — everything runs locally on your own computer.

> **Note:** Screenshots of each tab will be added here before storefront listing.

---

## What It Does

1. **Batch File Rename** — Add a prefix or suffix, find and replace text in filenames, and add zero-padded sequential numbering (`_001`, `_002`, ...). Always shows a full **before/after preview list** with conflict detection before changing a single file.
2. **Image Convert & Resize** — Bulk-convert images to **JPG**, **PNG**, or **WebP**, resize by maximum width while automatically preserving aspect ratio (without upscaling smaller images), and control output quality (`1–100`). Non-image files are skipped safely.
3. **Duplicate File Finder** — Scans folders using exact **SHA-256** content hashing to group identical files (even if they have different names), then moves duplicate copies into a folder of your choice while **keeping the first copy** untouched.
4. **Auto-Classify by Extension** — Automatically organizes messy folders (like `Downloads` or `Desktop`) into clean subfolders (`Documents`, `Images`, `Videos`, `Audio`, `Archives`, and `Others` for unknown extensions). Rules are stored in a simple, user-editable `classify_config.json` file.

---

## System Requirements

- **Windows EXE (recommended for buyers):**
  - Windows 10 or Windows 11 (64-bit)
  - **No installation required** — just download and double-click `BatchFileToolkit.exe`. Python is **not** needed.
- **Running from Source (optional, cross-platform):**
  - Python 3.10+ (tested on Python 3.12)
  - `Pillow` (`pip install -r requirements.txt`)

---

## How to Use (Desktop GUI)

Double-click **`BatchFileToolkit.exe`** (or run `python app.py` from source). The app opens a single window with four tabs:

### Tab 1: Batch Rename
1. Click **Browse...** to choose your target folder (optionally check **Include subfolders**).
2. Fill in any combination of **Prefix**, **Suffix**, **Find text / Replace with**, and **Sequential numbering** (start number, digit padding, separator, and prefix/suffix placement).
3. Click **Preview Rename** to inspect every old filename, new filename, and conflict check in the table.
4. Click **Apply Rename** and confirm to rename the files safely.

### Tab 2: Image Convert / Resize
1. Select a **Source Folder** and an **Output Folder** (leave Output Folder blank to save into a `converted` subfolder automatically).
2. Choose the target format (**JPG**, **PNG**, or **WebP**), optional **Max Width (px)**, and **Quality (1–100)**.
3. Click **Convert & Resize Images**. Transparent images converted to JPG are automatically composited onto a clean white background, and non-image files are skipped cleanly.

### Tab 3: Duplicate Finder
1. Select a **Scan Folder** (check **Include subfolders** if desired) and click **Scan (SHA-256)**.
2. Review each duplicate group in the table: the first file is marked **Keep**, and extra copies are marked **Move (Dup)**.
3. Choose a **Move Duplicates To** folder (e.g., `Duplicates_Review`) and click **Move Duplicates (Keep First)**. Nothing is permanently deleted — you can review and delete the moved copies whenever you are ready.

### Tab 4: Auto-Classify
1. Select the folder you want to organize.
2. Optionally edit the extension rules by clicking **Edit JSON...** (or editing `classify_config.json` in Notepad).
3. Click **Preview Classification** to verify where each file will go, then click **Classify Files** to move them into category subfolders. Any file whose extension isn't listed goes into `Others`.

---

## How to Use (Command-Line Interface)

Power users and Windows scripters can use **`BatchFileToolkit-CLI.exe`** (built alongside the GUI EXE) or run `python cli.py` directly:

```powershell
# 1. Preview and apply batch rename
BatchFileToolkit-CLI.exe rename "C:\Photos\Trip" --prefix "2026_" --find "IMG" --replace "Paris" --number --padding 3 --dry-run
BatchFileToolkit-CLI.exe rename "C:\Photos\Trip" --prefix "2026_" --find "IMG" --replace "Paris" --number --padding 3

# 2. Convert & resize images to WebP, max width 1280px, quality 80
BatchFileToolkit-CLI.exe images "C:\Photos\Raw" --output "C:\Photos\Web" --format WebP --max-width 1280 --quality 80

# 3. Find duplicates and move extras to a review folder
BatchFileToolkit-CLI.exe duplicates "C:\Downloads" --move-to "C:\Downloads\_Duplicates"

# 4. Auto-classify a folder with a custom JSON config
BatchFileToolkit-CLI.exe classify "C:\Downloads" --config classify_config.json --dry-run
BatchFileToolkit-CLI.exe classify "C:\Downloads" --config classify_config.json
```

Run `BatchFileToolkit-CLI.exe --help` or `BatchFileToolkit-CLI.exe <command> --help` to see all options.

---

## Customizing Auto-Classify (`classify_config.json`)

You can edit `classify_config.json` with any text editor or directly inside the app's **Edit JSON...** button:

```json
{
  "Documents": [".pdf", ".docx", ".txt", ".xlsx"],
  "Images": [".jpg", ".jpeg", ".png", ".webp"],
  "Videos": [".mp4", ".mkv", ".mov"],
  "Audio": [".mp3", ".wav", ".flac"],
  "Archives": [".zip", ".7z", ".rar"]
}
```

Add new categories (for example `"Code": [".py", ".js", ".html"]`) or move extensions between folders at any time. Any unrecognized extension automatically goes into `Others`.

---

## Building the Windows EXE Yourself

A PyInstaller spec file (`batch-file-toolkit.spec`) and a GitHub Actions workflow (`.github/workflows/build-exe.yml`) are included:

- **GitHub Actions:** Push to GitHub or trigger **Build Windows EXE** manually in the Actions tab. It runs on `windows-latest` with Python 3.12, runs the test suite, builds both `BatchFileToolkit.exe` (GUI) and `BatchFileToolkit-CLI.exe` (CLI), and uploads them as workflow artifacts.
- **Local Windows build:**
  ```powershell
  pip install pyinstaller -r requirements.txt
  pyinstaller --clean --noconfirm batch-file-toolkit.spec
  ```

---

## FAQ

**Does Batch File Toolkit require an internet connection or send my files anywhere?**  
No. It is 100% offline. Your files never leave your computer.

**Does Duplicate Finder permanently delete my files?**  
No. For safety, it moves duplicate copies into a folder you choose while leaving the first copy in place. You decide when to delete the moved folder.

**What happens if two files end up with the same name?**  
- In **Batch Rename**, conflicts are flagged in the preview list and skipped safely so existing files are never overwritten.
- In **Duplicate Finder**, **Auto-Classify**, and **Image Convert** (unless overwrite is checked), conflicting filenames automatically receive `_1`, `_2`, etc.

**Windows Defender SmartScreen showed a warning when opening the EXE. Why?**  
Unsigned indie Windows executables often trigger SmartScreen until they build reputation. Click **More info → Run anyway**, or build the EXE yourself directly from the included open-source Python files.

**Can I test the tool safely before running it on my real folders?**  
Yes! Check the included `demo/` folder and `demo/README.md` for small sample files and a step-by-step before/after walkthrough.

---

## License

MIT License — see [LICENSE](LICENSE) for details.
