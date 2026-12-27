# 🧹 Süpürge

*Süpürge* is Turkish for "broom": a free, open-source Windows disk cleaner that shows what it will delete first.
No ads, no telemetry, no networking code. **The interface is currently in Turkish only**; translations are welcome.

[Türkçe](README.md) · [Download](../../releases/latest) · [Report an issue](../../issues)

![Home screen](docs/ana-sayfa.png)

## Features

- **Drive C cleanup:** temp files, browser and app caches, crash reports. Inspect every category's files first.
- **Large files:** find, move to another drive, or recycle. Files that seem to belong to a program are flagged.
- **Duplicates:** matched by content, not name. At least one copy always stays.
- **Folder relocation:** moves a folder to another drive and leaves a junction. Can be undone.
- **Startup programs, broken shortcuts, Windows maintenance tools and app uninstall.** Runtimes and drivers are hidden from the uninstall list by default.

## Run

Download `Supurge.exe` from the [latest release](../../releases/latest), or with Python 3.10+:

```
git clone https://github.com/cinane/supurge.git
cd supurge
pip install -r requirements.txt
python main.py
```

The executable is unsigned, so Windows SmartScreen may warn you.

## How to use

1. Press **Tara** (Scan). Scanning deletes nothing.
2. Open **C temizliği** (Drive C cleanup), inspect the categories, and untick what you want to keep.
3. Close your browsers, press **Seçilenleri temizle** (Clean selected) and confirm.
4. Need more space? Check **Büyük dosyalar** (Large files) and move them to another drive.

## Found a bug?

Press **Hata bildir** (Report a bug) at the bottom left, review the log, then paste it into the
[issue form](../../issues/new?template=hata.yml). English reports are welcome. Issues are public: your user name
is masked, but file and folder names may appear. The log stays on your PC unless you send it.

## Good to know

- Drive C cleanup deletes **permanently**. Large files, duplicates and shortcuts go to the Recycle Bin.
- Temp files from the last 24 hours, linked folders and cloud-only files are skipped.
- Relocation copies first, checks the file list and sizes, and removes the original last.
- No registry "cleaning" and no RAM "boosting", on purpose.

## License

[MIT](LICENSE), without warranty. Built by cinane together with Claude.
