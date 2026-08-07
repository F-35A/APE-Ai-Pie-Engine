# AI Pie Engine (APE)

"Anyone can turn their imagination into a game."

A beginner-friendly, Unity-workflow-inspired 2D game engine written entirely
in Python, designed from the ground up for direct AI-agent collaboration.

## Status

Phase 10-17 complete, plus **a real complete game built with the
engine** (`projects/GemRun/`) that found and fixed four genuine engine
bugs no amount of unit testing had surfaced.

- Phase 10-16 ✅ tilemaps, templates, UI, animation, Build Game, prefabs,
  Project tab, in-editor Script Editor with autocomplete, scroll-safe Inspector
- Phase 17 ✅ **SaveSystem** (`engine/save/`) -- the engine's first player-data
  persistence, and the **Awake/Start two-phase component lifecycle**
  (`Component.on_awake`) -- both added because a real game needed them,
  not speculatively
- Packaging ✅ `ape.spec` (editor) + `build_player` (per-project game export)
  + CI builds for Windows and Linux, auto-released

### Auto-refreshing Project panel

Creating a script or prefab -- from the editor's own menus, or from an AI
agent's `CreateScript`/`CreatePrefab`/`ImportAsset` tool call -- now
refreshes the Project panel automatically. Both paths route through the
same events (`scripts_reloaded`, `prefabs_changed`, `assets_changed`) the
editor already subscribes to, rather than each creation site needing to
remember to call `refresh()` itself -- which is exactly the gap that
existed before: the human-facing "New Script" menu action never refreshed
the panel at all, and an AI-created script or asset had no way to notify
an open editor of anything.

### Gem Run: dogfooding this engine on a real game

`projects/GemRun/` is a complete, playable 3-level platformer built using
only this engine's public APIs (`SceneCommandExecutor`, the same one the
editor and the AI Integration Layer use) — lives, gem collection, a
patrolling enemy, spike hazards, a HUD, win/game-over screens with a
Restart button, and a persisted best score. Built specifically to answer
"can you actually make a game with this," not to demonstrate features in
isolation. It found four real bugs, all fixed and covered by regression
tests:

1. **`scene.audio`/`scene.app` only wired up inside `Application.run()`.**
   Anything driving the engine headlessly — this repo's entire test
   suite, every verification script written all session — never got a
   working reference, silently forcing manual workarounds everywhere.
   Moved to `__init__`.
2. **The `Input` facade had the identical bug**, for the identical
   reason: `PlayerController` read `Input.get_axis("Horizontal")` and got
   `0.0` forever outside `run()`. Same fix, same place.
3. **No cross-script imports.** `ScriptLoader` loads every project script
   under a synthetic namespaced module, so a plain `from game_manager
   import find_manager` between two user scripts fails with
   `ModuleNotFoundError` — found when a player falling into a pit
   crashed the game. The working pattern (documented in
   `player_controller.py`): look the class up by name through the
   registry, then find the live instance through the scene.
4. **No Unity-style Awake/Start two-phase init.** A GameManager loading
   persisted state in `start()` had that state overwritten because
   another object's `update()` ran first in the same frame, interacted
   with GameManager before its own `start()` had fired, and then
   GameManager's own delayed `start()` silently clobbered the change.
   Added `Component.on_awake()`, guaranteed scene-wide before any `start`.

A fifth issue was a bug in the *game script*, not the engine — using
`save.set(key, None)` to mean "no value" doesn't work with `dict.get`
semantics, it stores a real `None`. Fixed by adding `SaveSystem.delete()`.

Verified end-to-end, not just unit-by-unit: a full 3-level clear with
every gem collected, a fresh `Application` instance afterward confirming
`best_score` persisted to disk, the game-over path on 0 lives, the
Restart button, and — after fixing all of the above — an actual `Build
Game` export run and launched as a standalone executable, which correctly
loaded its 9 bundled scripts and booted into Level1.

### Autocomplete

The Script Editor (`editor/code_editor.py`) now completes as you type:
a couple of letters brings up a short popup of matching Python
keywords/builtins plus a handful of Component method skeletons
(`update`, `start`, `on_collision_enter`, ...). Picking one inserts the
**whole shape**, not just the word — typing "p" and choosing "print"
gives `print("")` with the cursor already between the quotes, ready to
type. Ctrl+Space opens the list on demand. No syntax highlighting or
static analysis — a real IDE is its own project, and anyone who wants one
can keep editing the same file externally; saving from either place lands
on disk the same way and hot-reloads identically.

### Prefabs

Right-click any object in the Hierarchy → **Create Prefab...** saves it
(with its full subtree of children and components) as a `.prefab` JSON
file — the exact same shape a scene already serializes objects into, just
addressed as a reusable template instead of a scene member. Double-click
a prefab in the **Project** tab to stamp out a fresh instance, each with
its own new object id. Also exposed to the AI Integration Layer as
`CreatePrefab` (CONFIRM tier) and `InstantiatePrefab` (SAFE tier — additive
and cleanly undoable, same as `CreateObject`).

**Scope note:** no live link back to the source prefab in v1 — editing a
saved `.prefab` file does not propagate to objects already instantiated
from it, and there's no "Apply to Prefab" workflow. That's a meaningfully
bigger feature (override tracking, nested prefabs); this gives the two
operations — save a configured object as a template, stamp out copies —
that cover most of what a prefab is actually used for in a small project.

### Project tab

The bottom dock is now tabbed: **Console** (unchanged) and **Project**,
a Unity-style browser over the project's `scripts/`, `prefabs/`, and
`assets/` folders. Double-click a script to open it in the built-in
**Script Editor** — a plain (no syntax highlighting) text editor good
enough to write or fix a short Component without leaving the app;
Ctrl+S / "Save & Reload" writes the file and hot-reloads it immediately,
same as saving from an external editor would.

### Scroll-safe Inspector

Every numeric field and dropdown in the Inspector (and the Project
Wizard's resolution fields) now ignores the mouse wheel unless it's
actually focused — fixes a classic Qt gotcha where scrolling the panel
with the cursor passing over a "mass" or "position X" field silently
changed that value instead of scrolling past it. See `editor/widgets.py`.

### New Script

Scripts > New Script... prompts for a name and writes a ready-to-edit
`Component` skeleton into the project's `scripts/` folder, then hot-loads
it immediately -- the same file the AI Integration Layer's `CreateScript`
tool would produce, just triggered from a menu instead of a tool call. It
shows up in the Inspector's Add Component list right away.

### Build Game

File > Build Game... is distinct from the editor's own packaging
(`ape.spec`, which packages the *editor*): this exports **the game the
user is making** as its own standalone executable a player can run with
no editor UI, no PySide6, and no visibility into scenes or scripts beyond
what got bundled. Runs in a background thread with live log output, and
is also exposed to the AI Integration Layer as the `BuildGame` tool
(DESTRUCTIVE tier -- a real build takes real time and disk space, so an
agent needs confirmation before kicking one off unprompted). Same-OS
limitation as every other packaging step in this engine: it can only
produce an executable for the OS the editor is currently running on.

### UI system

Screen-space overlay only (no world-space canvases in v1). `Canvas` marks
the root; `RectTransform` positions children by **anchor** (a normalized
0-1 point/region on the canvas) + a pixel offset from it — resize-safe by
construction, the same convention Unity's UI uses. `UIImage`/`UIText` draw;
`Button` + `UISystem` handle hover/press/click, with topmost-wins hit
testing and standard "press and release must land on the same button"
semantics.

**Anchor gotcha (matches Unity, not a bug):** `anchored_position` offsets
the element's *center*, not its corner — see `RectTransform`'s docstring
for the worked example. No custom fonts in v1; text renders with the
backend's built-in default font, so a first UI label needs zero font
files, matching every other placeholder-capable component in the engine.

### Animation system

`Animator` plays a sprite-sheet strip through the same `TilesetLoader`
that slices tilemap sheets — an animation strip *is* a tileset, just
stepped through in sequence rather than painted onto a grid, so a dozen
identical enemies sharing one walk cycle load and slice it once. One clip
per Animator in v1; a named multi-clip state machine is a natural
extension behind the same component, not implemented here.

### Executable packaging

`ape.spec` builds a single-file, windowed `ape`/`ape.exe` with PyInstaller.
**PyInstaller cannot cross-compile** — a `.exe` can only be produced by
running PyInstaller on Windows, so this was built and verified as a Linux
binary in this dev environment (launched, created a project, loaded
scripts — confirmed, not assumed) to validate the spec itself. Getting the
actual `.exe`:

- **GitHub Actions (no Windows machine needed):** push this repo, then
  run the "Build Windows executable" workflow (or push a `v*` tag). It
  builds on a real Windows runner, **launches the built exe and confirms
  it creates a project** before uploading it — not just that compilation
  succeeded. See `packaging/README.md`.
- **On your own Windows machine:** `pip install -e ".[dev]" pyinstaller`
  then `pyinstaller ape.spec` → `dist\ape.exe`.

A frozen build can't write into its own (temporary) extraction directory,
so `ape.exe` with no arguments opens a fresh project under
`%USERPROFILE%\AI Pie Engine Projects\MyGame` rather than the repo's
example-populated DemoProject — running from source is unaffected.

### Tilemap system

`Grid` defines cell size; one or more `Tilemap` children hold sparse
painted-cell data; `TilemapRenderer` draws it, camera-culled so a huge map
costs no more per frame than what's on screen; `TilemapCollider2D` derives
collision from painted cells (solid by default, per-tile-type override
available). All four share the same sorting and physics pipeline sprites
and regular colliders use — a tile layer can be given a `sorting_layer`
to draw in front of the player, and a body standing on tiles behaves
exactly like standing on a `BoxCollider2D`.

**Scope note:** one representative contact per (tilemap, other) pair per
physics step — adequate for standing, walking, and landing on tile
ground, not a full per-cell contact manifold. Boxes only; rotation is not
simulated on tilemap cells, matching the engine's existing box-collider
scope.

### Project templates

| Template | Physics | Tilemap default | Notable difference |
|---|---|---|---|
| Empty 2D | on | off | Just a camera. |
| Platformer | on | on | Side view, gravity, solid ground. |
| Top Down | on | on | No gravity, floor tiles are **walkable, not solid**. |
| Top Down (Angled) | on | on | Same as Top Down, with 2:1 rectangular cells for a 3/4-view look. |
| Visual Novel | off | off | Fixed camera + full-frame background only. |
| Custom | on | off | No assumptions. |

Top Down's floor tiles are deliberately non-solid — a top-down floor is
meant to be walked on, not blocked by; only a separate walls/obstacles
layer (added by the user) would carry collision. Getting this backwards
was one of several real bugs caught by actually running each template's
starter scene through the physics simulator while building this feature,
rather than only checking that the objects existed.

**Honest scope note on "angled" top-down:** this is a strictly 2D,
orthographic engine with no camera rotation or depth axis, so
`TopDownAngled` cannot give true isometric depth sorting. What it provides
honestly: rectangular tile cells (the standard 2D-tool trick for an
oblique look) plus the Y-based draw sorting every template already gets.

### AI Integration Layer

Every tool call takes the same path:

    tool call → schema validation → permission check → SceneCommandExecutor

That last step is the same object the Inspector and Hierarchy use, so an
AI cannot reach a mutation the editor cannot, cannot skip validation, and
every change it makes lands in the same undo stack tagged `ai`. One Ctrl+Z
undoes an AI edit exactly like a manual one.

**Permission tiers.** Read-only queries and additive edits (`CreateObject`,
`AddComponent`) are auto-approved — prompting for every one would train
users to click Approve without reading. Changes to hand-tuned state
(`SetProperty`, `RemoveComponent`) ask. Irreversible actions
(`DeleteObject`, `SaveScene`, `ImportAsset`, `RunProject`) always ask, and
**fail closed**: with no user available to prompt, they are refused rather
than allowed.

**Sandboxing.** `CreateScript` and `ImportAsset` confine writes to the
project's `scripts/` and `assets/` folders; `../../` paths are rejected.

**Protocol.** `MCPAdapter` speaks JSON-RPC over any transport;
`ape-mcp` provides stdio for MCP clients. The adapter only translates
envelopes — it holds no authority of its own, so a protocol bug cannot
become a safety bug. Adding a second protocol touches no engine code.

### Editor architecture

Every mutation — a click in the Inspector, a drag in the Hierarchy, a menu
action, and (in Phase 9) an AI tool call — goes through one
`SceneCommandExecutor`. That is why undo works uniformly, why the AI can
never desync from what's on screen, and why the Console can show *who*
made each change. The executor has no Qt dependency and is fully tested
without a display.

The Scene View embeds the **real** `RenderSystem` rather than
reimplementing drawing in Qt, so the editor shows exactly what the player
will see.

### Beginner workflow

    ape ~/MyGame  →  GameObject > Create Empty  →  Add Component  →  Play

### Audio notes

- Volume is `clip x bus x master`, with master / sfx / music buses — exactly
  what an options menu needs.
- **Audio failure is never fatal.** With no sound device (CI, containers,
  machines without a sound server), a `NullAudioBackend` takes over: the
  game runs normally, silently, with one Console warning.
- `systems.audio: false` in `project.ape` skips the mixer entirely.

### Physics notes

- Box colliders are **axis-aligned**; a GameObject's rotation affects its
  sprite, not its box. Circles rotate correctly (they are symmetric).
- Bodies have linear velocity only — collisions do not induce spin.
- A collider with no `Rigidbody2D` is static geometry: walls and floors
  need no extra component.
- Settled stacks sink roughly 2-4% of a body's height. That is normal for
  an iterative impulse solver at this scale and is pinned by tests.

## Writing scripts

Drop a `.py` file in your project's `scripts/` folder:

```python
from engine.components.component import Component
from engine.input import Input, Key

class PlayerController(Component):
    serialized_fields = ("speed",)   # saved, shown in Inspector, AI-editable

    def __init__(self):
        super().__init__()
        self.speed = 5.0

    def update(self, delta_time):
        if Input.get_key(Key.SPACE):
            ...
```

It is registered automatically, appears in Add Component, and reloads
within half a second when you save — without restarting the game, and
keeping the values you tuned. See
`projects/DemoProject/scripts/example_components.py`.

## Requirements

- Python 3.12+
- Windows, macOS, or Linux (pygame-ce and PySide6 are cross-platform)

## Setup

```bash
# 1. Clone / enter the repo
cd AI_Pie_Engine

# 2. Create and activate a virtual environment
python3.12 -m venv .venv
source .venv/bin/activate        # macOS/Linux
.venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -e ".[dev]"          # editable install with dev tools
# or, without pyproject-based install:
pip install -r requirements.txt

# 4. Run the Phase 1 demo (opens a window running the core loop)
python main.py

# 5. Run the test suite
pytest

# 6. (optional) Type-check and lint
mypy engine
ruff check engine tests
```

## Repository layout

See `docs/architecture_roadmap.md` for the full architecture analysis. In short:

- `engine/` — the engine itself, organized into independent subsystems
  (`core`, `project`, `scene`, `components`, `rendering`, `physics`, `audio`,
  `input`, `animation`, `ui`, `resources`, `scripting`, `localization`,
  `ai_integration`).
- `editor/` — the PySide6-based editor UI (Hierarchy, Inspector, Scene View,
  Game View, Asset Browser, Project Wizard, Console).
- `projects/` — user game projects live here, each with its own `project.ape`.
- `tests/` — unit tests, mirroring the `engine/` structure.
- `docs/` — architecture and API documentation (English + Korean).

## Project files

Every project has a `project.ape` file at its root (JSON) holding engine
version, project name, editor language, template, enabled systems, and
display settings. It intentionally contains no runtime/gameplay data — see
`engine/project/project_config.py`.
