# Packaging AI Pie Engine as a standalone executable

## Important: this must be built on the target OS

PyInstaller **does not cross-compile**. It bundles the Python interpreter
and libraries of the machine it runs *on* into an executable *for* that
machine. There is no way to produce a working `ape.exe` by running
PyInstaller on Linux or macOS — a `.exe` can only come from PyInstaller
running on Windows.

This repo was developed in a Linux container, so `ape.spec` has been
built and verified here as a **Linux** binary (`dist/ape`, confirmed to
launch, create a project, and load scripts) — that's what validates the
spec file itself is correct. Producing the actual `.exe` needs one of the
two paths below.

## Path 1 — GitHub Actions (recommended, no Windows machine needed)

`.github/workflows/build-windows.yml` is already set up. Push this repo
to GitHub and either:

- Push a tag matching `v*` (e.g. `git tag v0.1.0 && git push --tags`), or
- Open the repo's **Actions** tab → "Build Windows executable" → **Run workflow**

It runs on a real `windows-latest` runner: installs dependencies, runs the
full test suite, builds with PyInstaller, **launches the built `.exe` and
verifies it actually starts and creates a project** (not just that the
build step succeeded), then uploads `ape.exe` as a downloadable workflow
artifact. This is the same "build on a real instance of the target OS"
approach Unity, Godot, and virtually every cross-platform engine's own
release pipeline uses — there isn't a shortcut around it, only automation
around it.

## Path 2 — Build it yourself on a Windows machine

```powershell
git clone <this-repo>
cd AI_Pie_Engine
python -m pip install -e ".[dev]"
python -m pip install pyinstaller
pyinstaller ape.spec
```

`dist\ape.exe` is the result — a single-file, windowed (no console)
executable. Double-click it, or from PowerShell:

```powershell
dist\ape.exe                      # opens ~\AI Pie Engine Projects\MyGame
dist\ape.exe "C:\path\to\MyGame"  # opens (or creates) a specific project
```

## What's bundled vs. what isn't

- **Bundled:** the editor, the engine, PySide6/Qt, pygame-ce, and the
  English/Korean locale JSON files (loaded by path at runtime, so they
  have to ship as data files, not just importable Python).
- **Not bundled:** the repo's `projects/DemoProject` example. A frozen
  build can't write into its own extracted bundle (that location is
  temporary and doesn't survive closing the app), so `ape.exe` with no
  project argument creates a **fresh Empty2D project** under
  `%USERPROFILE%\AI Pie Engine Projects\MyGame` instead — see
  `editor/launch.py`'s `_default_project_root` for the full reasoning.
  Running from source (`python main.py` / `ape` via `pip install -e .`)
  is unaffected and still opens the example-populated DemoProject as
  before.

## Reducing the size

The unstripped Linux build here came out to ~83MB, almost entirely Qt and
pygame's own binaries — normal for a PyInstaller-bundled Qt app, and
`ape.exe` will be in the same range. `ape.spec` already excludes Qt
modules the editor doesn't use (WebEngine, Network, Qml, Quick) and skips
UPX compression deliberately: UPX-compressed PyInstaller binaries are a
frequent false-positive trigger for Windows Defender and other antivirus
software, which is a worse problem for something meant to be downloaded
and run by other people than a larger file size is.

## Adding an icon

`ape.spec`'s `EXE(...)` call has an `icon=None` placeholder. Drop an
`.ico` file at `packaging/ape.ico` and change it to
`icon="packaging/ape.ico"`.
