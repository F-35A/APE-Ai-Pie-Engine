# AI Pie Engine (APE) — Architecture Analysis & Development Roadmap

> Phase 0 deliverable, per your "First Task" instructions: analysis, roadmap, folder structure, core classes, implementation order — no engine code yet. AI Integration Layer design is included since you specified it should shape the architecture from day one, not be bolted on later.

---

## 1. Architecture Analysis

### 1.1 The core pattern: GameObject + Component (classic Unity model, not ECS)

You explicitly said "do not create a completely different architecture" and "maintain the familiar Unity workflow." That rules out a pure data-oriented ECS (like Bevy/EnTT-style). Instead:

- `GameObject` is a **container** — it owns a list of `Component` instances and has identity, a name, a `Transform`, active/inactive state, and a parent/children hierarchy.
- `Component` is **behavior + data** attached to a GameObject. Components reference `self.game_object` to reach siblings (`get_component(Rigidbody2D)`), exactly like Unity's `GetComponent<T>()`.
- This is simpler to reason about for beginners than ECS, at some cost to raw performance for very large scenes. Given the target audience (beginners, hobbyists), this tradeoff is correct. If performance ever becomes a problem, hot-path systems (physics broad-phase, particle systems) can internally use flat arrays without exposing that to the user-facing API.

### 1.2 Why this shape drives everything else

Because AI agents need to manipulate the same object graph a human uses in the Inspector, the **AI Integration Layer cannot be a side door** — it has to operate through the exact same mutation path as the Editor UI. Concretely: Inspector edits and AI tool calls both go through one internal `SceneCommandExecutor`. This guarantees:
- AI never desyncs from what's on screen.
- Undo/redo, validation, and permission checks apply uniformly whether a human or an AI triggered the change.
- We don't have to maintain two parallel mutation code paths.

This single decision is the backbone of the whole design, so it's called out here before the folder structure.

---

## 2. Engine Structure (folder layout)

```
AI_Pie_Engine/
│
├── engine/
│   ├── core/
│   │   ├── application.py        # main entry point, owns the game loop
│   │   ├── game_loop.py          # fixed-timestep update/render loop
│   │   ├── time.py               # delta_time, fixed_delta_time, time_scale
│   │   └── events.py             # engine-wide EventBus (pub/sub)
│   │
│   ├── scene/
│   │   ├── scene.py              # Scene: root of a GameObject tree
│   │   ├── scene_manager.py      # load/unload/switch scenes
│   │   └── game_object.py        # GameObject class
│   │
│   ├── components/
│   │   ├── component.py          # base Component class
│   │   ├── transform.py
│   │   ├── sprite_renderer.py
│   │   ├── camera.py
│   │   ├── collider2d.py
│   │   └── rigidbody2d.py
│   │
│   ├── rendering/                # pygame-ce backed renderer, draw order, batching
│   ├── physics/                  # custom 2D physics: broadphase, narrowphase, solver
│   ├── audio/                    # sound/music playback, mixing
│   ├── input/                    # keyboard/mouse/gamepad abstraction
│   ├── animation/                # sprite animation, tweening
│   ├── ui/                       # in-game UI components (Canvas, Button, Text...)
│   ├── resources/                # asset loading, caching, resource manager
│   ├── scripting/                # Python component loading/hot-reload sandbox
│   │
│   ├── localization/             # en/ko string tables, locale switching
│   │
│   └── ai_integration/           # NEW — AI Integration Layer (see section 5)
│       ├── command_registry.py   # registers all AI-callable tools
│       ├── command_executor.py   # SceneCommandExecutor — shared by Editor + AI
│       ├── project_context.py    # serializes project/scene state for an AI agent
│       ├── permissions.py        # permission levels + confirmation gate
│       ├── protocol/             # adapter layer (MCP-compatible server, etc.)
│       └── history.py            # undo/redo + audit log of AI actions
│
├── editor/
│   ├── hierarchy/                # left panel
│   ├── inspector/                # right panel
│   ├── scene_view/                # center panel — world editing
│   ├── game_view/                # play-mode preview
│   ├── asset_browser/            # bottom panel
│   ├── project_wizard/           # new-project flow, templates
│   └── console/                  # log/error output
│
├── projects/                     # user projects live here (data, not code)
│
├── tests/                        # unit tests, mirrors engine/ structure
└── docs/                         # architecture docs, API reference (en/ko)
```

Each top-level folder under `engine/` is independent and communicates only through well-defined interfaces (mostly the `EventBus` and explicit method calls) — no folder reaches into another's internals directly. This satisfies your "keep systems independent" rule and matters *especially* for `ai_integration/`, since it must not need to know about pygame or PySide6 internals to function.

---

## 3. Core Classes and Relationships

### 3.1 Foundation layer

| Class | Responsibility | Key relationships |
|---|---|---|
| `Application` | Owns the game loop, window, and top-level systems (renderer, input, audio, scene manager) | Creates and holds one `SceneManager`, one `Time`, one `EventBus` |
| `GameLoop` | Fixed-timestep update, variable-rate render | Calls `Scene.update()` then `Scene.render()` each frame |
| `Time` | `delta_time`, `fixed_delta_time`, `time_scale`, `elapsed_time` | Read-only singleton-like service passed into `update()` calls |
| `EventBus` | Engine-wide pub/sub (`on_collision`, `on_scene_loaded`, etc.) | Used by physics, UI, scripting, and `ai_integration` alike |

### 3.2 Scene layer

| Class | Responsibility | Key relationships |
|---|---|---|
| `Scene` | Root container for a tree of `GameObject`s | Owns a list of root `GameObject`s; knows how to serialize/deserialize to a scene file |
| `SceneManager` | Load, unload, switch active scene | Holds reference to the current `Scene`; fires `on_scene_loaded`/`on_scene_unloaded` |
| `GameObject` | Named entity with a `Transform`, a component list, active state, and optional parent/children | Always has exactly one `Transform`; other components are optional |

### 3.3 Component layer

| Class | Responsibility | Key relationships |
|---|---|---|
| `Component` (base) | Lifecycle hooks: `on_add`, `start`, `update(delta_time)`, `on_destroy` | Holds `self.game_object` back-reference |
| `Transform` | Position, rotation, scale, parent-relative math | Every `GameObject` has exactly one; not removable |
| `SpriteRenderer` | Holds a texture reference + draw layer | Read by the `rendering` system each frame |
| `Camera` | Defines the viewport/projection | `rendering` queries the active `Camera` component |
| `Collider2D` | Shape used for collision detection | Read by `physics` broadphase |
| `Rigidbody2D` | Mass, velocity, physics simulation flags | Written to by `physics` solver each fixed step |
| User scripts (e.g. `PlayerController`) | Subclass `Component`, same lifecycle | Attached like any other component |

### 3.4 AI Integration layer (new, see section 5 for detail)

| Class | Responsibility |
|---|---|
| `SceneCommandExecutor` | The **single mutation gateway** for scene/GameObject/component changes — used by both Editor UI and AI tools |
| `CommandRegistry` | Maps tool names (`CreateObject`, `AddComponent`, ...) to executor methods + JSON schemas |
| `PermissionManager` | Classifies each command as safe / needs-confirmation / destructive, and gates execution accordingly |
| `ProjectContextProvider` | Produces a structured, token-efficient snapshot of the project/scene for an AI agent to reason over |
| `HistoryLog` | Undo/redo stack + audit trail of who (human/AI) made each change |
| Protocol adapters (`protocol/`) | Expose the above over MCP-style or custom JSON-RPC transports |

---

## 4. Implementation Order (with rationale)

Each phase should be genuinely runnable/testable before moving to the next — no phase depends on unfinished work from a later one.

1. **Core loop** (`core/`) — `Application`, `GameLoop`, `Time`, `EventBus`. Nothing renders yet; just prove the loop ticks at a stable rate. *Everything else depends on this existing and being correct.*
2. **Scene graph** (`scene/`, base `Component`, `Transform`) — `GameObject` creation, parenting, and the component attach/detach lifecycle, with no visuals. Testable via unit tests and console output.
3. **Minimal rendering** (`rendering/`, `SpriteRenderer`, `Camera`) — get a colored square on screen via pygame-ce. This is the first visually verifiable milestone.
4. **Input** (`input/`) — keyboard/mouse polling abstraction, needed before scripting is useful.
5. **Scripting** (`scripting/`) — load user-authored `Component` subclasses, call `start`/`update`. This is when the engine becomes "programmable."
6. **Physics** (`physics/`, `Collider2D`, `Rigidbody2D`) — basic AABB/circle collision, then a simple solver. Kept last among core systems because it's the most bug-prone and benefits from everything above already being stable.
7. **Resources & Audio** (`resources/`, `audio/`) — asset loading/caching, sound playback.
8. **Editor shell** (`editor/`) — PySide6 window with Hierarchy / Inspector / Scene View / Game View / Console panels, wired to the *same* `SceneCommandExecutor` that will later serve the AI layer. Building the editor on top of the executor now (rather than editor-does-it-directly-then-AI-layer-is-added-later) avoids a costly refactor.
9. **AI Integration Layer** (`ai_integration/`) — since the executor + permission boundary already exist from step 8, this phase is mostly: define the tool schemas, wire `CommandRegistry`, write the protocol adapter. This ordering is why section 1.2 matters — it's cheap now, expensive if bolted on after editor and AI layers evolve independently.
10. **Project wizard & templates** (`editor/project_wizard/`) — Empty 2D first; other templates (Platformer, Top Down, Pixel Art, Visual Novel) are increasingly opinionated presets built from the same primitives.
11. **Tilemap system** (`components/tilemap`, editor tile painting) — optional per-project, built once GameObject/Component/Collider2D are stable, since tile collision reuses `Collider2D`.
12. **UI system, animation, localization strings, polish, docs, tests throughout** — these are cross-cutting and get filled in incrementally alongside every phase above rather than as one final phase; called out here so they aren't forgotten.

---

## 5. AI Integration Layer — Design

### 5.1 Principle: AI never touches files directly

All AI actions go through `SceneCommandExecutor`, the same object the Editor's Inspector/Hierarchy panels call into. The AI never writes to `.scene` or `.py` files itself — it calls a tool, the executor validates and applies the change in memory, and the *existing* save pipeline (`SaveScene`) is what persists it. This guarantees AI-made changes are always in a structurally valid state, since they went through the same validation as human edits.

### 5.2 Exposed tools

Matches your list, each backed by a JSON schema (name, args, return type) registered in `CommandRegistry`:

`CreateObject`, `DeleteObject`, `AddComponent`, `RemoveComponent`, `SetProperty`, `CreateScript`, `ImportAsset`, `SaveScene`, `LoadScene`, `RunProject`

Each tool call is a structured request/response, e.g. conceptually:

```
{ "tool": "AddComponent", "args": { "object_id": "Player", "component": "Rigidbody2D" } }
→ { "status": "ok", "result": { "component_id": "..." } }
```

### 5.3 Project context for the AI

`ProjectContextProvider` builds a compact snapshot rather than dumping raw scene files — a scene tree summary (object names, components, key properties), the active template/settings, and recent console/errors. This keeps AI prompts small and relevant, and is the same kind of context a human collaborator would want summarized rather than reading raw XML/JSON.

### 5.4 Permission model

Three tiers, checked by `PermissionManager` before `SceneCommandExecutor` applies anything:

- **Safe / auto-approved** — read-only queries (`GetProjectContext`, inspecting objects), and additive, easily-undoable actions like `CreateObject` or `AddComponent` on a *new* object.
- **Needs confirmation** — actions that alter existing state a user may have hand-tuned: `SetProperty` on an existing object, `RemoveComponent`, overwriting a script.
- **Destructive / always confirm** — `DeleteObject`, `SaveScene` (overwrites a file), `ImportAsset` that would replace an existing asset, `RunProject` if it could execute arbitrary user code paths.

Every tier is logged to `HistoryLog` with an actor tag (`human` or `ai`), so any AI action can be undone exactly like a manual edit, and the audit trail makes "what did the AI just do to my project" always answerable.

### 5.5 Protocol adapters

`ai_integration/protocol/` is kept separate from `command_registry.py` so the *tool definitions* are transport-agnostic. Initial adapter targets:
- An MCP-compatible server (so Claude or other MCP clients can connect directly), exposing the `CommandRegistry` tools 1:1 as MCP tools.
- A simpler local JSON-RPC/stdio adapter for embedding an AI assistant panel inside the editor itself later.

Because both adapters call the same `CommandRegistry` → `SceneCommandExecutor` path, adding a second protocol later doesn't touch engine logic at all.

---

## 6. Decisions I'd like your sign-off on before implementation starts

1. **Rendering backend confirmation**: pygame-ce for runtime rendering, PySide6 for editor chrome — confirmed correct pairing? (PySide6 will need to embed a pygame surface or an OpenGL/QPainter viewport for the Scene View; worth deciding now since it affects the `rendering/` interface.)
2. **Script sandboxing depth**: how strict should `scripting/`'s sandbox be? Full Python (trusted, simplest, matches "advanced users want full scripting control") vs. a restricted subset (safer for AI-generated or shared scripts). My recommendation: full Python for now, since `PermissionManager` already gates AI actions — sandboxing scripts themselves can be a later hardening pass rather than a v1 blocker.
3. **Fixed vs. variable timestep** for physics — recommend fixed 1/60s physics step decoupled from render rate (standard, avoids physics instability), confirm you're fine with that default.
4. **Save format** — plain JSON for `.scene` files (human-diffable, easy for both the editor and AI layer to reason about) vs. a binary format. Recommend JSON for v1.

Once you confirm or adjust these, I'll start on Phase 1 (core loop) with full docstrings, type hints, and unit tests as specified.
