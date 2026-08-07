"""The AI Pie Engine editor main window.

Unity-style four-pane layout, as specified:

    +------------+---------------------------+------------+
    | Hierarchy  |        Scene View         | Inspector  |
    |            |     (Play / Stop)         |            |
    +------------+---------------------------+------------+
    |                    Console                          |
    +-----------------------------------------------------+

The window owns no engine state. It holds an `Application` (scenes,
renderer, physics, audio, scripts) and a `SceneCommandExecutor`, and every
panel mutates through the executor. So the menu bar, the Inspector, a drag
in the Hierarchy, and -- from Phase 9 -- an AI tool call are all the same
operation with the same undo behavior.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QTabWidget,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.core.application import Application
from engine.localization import current as current_localizer
from engine.localization import tr
from editor.editor_settings import EditorSettings
from editor.theme import ThemeName, build_stylesheet, get_theme
from editor.panels.console_panel import ConsoleLogHandler, ConsolePanel
from editor.panels.hierarchy_panel import HierarchyPanel
from editor.panels.project_panel import ProjectPanel
from editor.panels.script_editor_dialog import ScriptEditorDialog
from editor.panels.inspector_panel import InspectorPanel
from editor.panels.scene_view import SceneView

#: How often edited scripts are picked up while the editor is open.
SCRIPT_POLL_MS: int = 1000

#: Initial dock sizes. Qt otherwise distributes space by size hints alone,
#: which collapses the Inspector to a unusably narrow strip -- and the
#: Inspector is the panel a user spends most of their time in.
#: Display names for locales, shown in their own language so a user can
#: find their language without reading the current one.
LANGUAGE_NAMES = {"en-US": "English", "ko-KR": "\ud55c\uad6d\uc5b4"}

HIERARCHY_WIDTH: int = 260
INSPECTOR_WIDTH: int = 340
CONSOLE_HEIGHT: int = 180


class EditorWindow(QMainWindow):
    """The editor's main window."""

    def __init__(self, project_root: Path | str) -> None:
        super().__init__()

        # Headless renderer: the engine draws to an offscreen surface that
        # the Scene View blits, instead of opening a second OS window.
        self.application = Application(project_root, headless=True)
        self.executor = SceneCommandExecutor(
            scene=None,
            registry=self.application.scripts.registry,
            events=self.application.events,
        )

        self.settings = EditorSettings.load(self.application.project_root)
        # project.ape's language is the project default; a choice made in
        # the View menu overrides it for this user.
        current_localizer().set_locale(
            self.settings.language or self.application.config.language
        )

        self.resize(1400, 860)
        self._build_panels()
        self._build_menu()
        self._connect_signals()
        self.apply_theme(self.settings.theme, save=False)
        self.retranslate()
        self._load_initial_scene()

    # --- Construction ----------------------------------------------------------

    def _build_panels(self) -> None:
        self._docks: dict[str, QDockWidget] = {}
        self._translatable_actions: list[tuple[QAction, str]] = []
        self.console = ConsolePanel()
        self.hierarchy = HierarchyPanel(self.executor)
        self.inspector = InspectorPanel(self.executor)
        self.scene_view = SceneView(self.application, self.executor)

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.addLayout(self._build_toolbar())
        center_layout.addWidget(self.scene_view)
        self.setCentralWidget(center)

        hierarchy_dock = self._add_dock(
            "panel.hierarchy", self.hierarchy, Qt.LeftDockWidgetArea
        )
        inspector_dock = self._add_dock(
            "panel.inspector", self.inspector, Qt.RightDockWidgetArea
        )
        self.project_panel = ProjectPanel(self.executor)
        self.project_panel.edit_script_requested.connect(self._edit_script)

        self.bottom_tabs = QTabWidget()
        self.bottom_tabs.addTab(self.console, tr("panel.console"))
        self.bottom_tabs.addTab(self.project_panel, tr("panel.project"))

        console_dock = QDockWidget(tr("panel.console"), self)
        console_dock.setWidget(self.bottom_tabs)
        console_dock.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.addDockWidget(Qt.BottomDockWidgetArea, console_dock)
        self._docks["panel.console"] = console_dock

        # Explicit starting sizes; the user can still drag them afterwards.
        self.hierarchy.setMinimumWidth(180)
        self.inspector.setMinimumWidth(260)
        self.console.setMinimumHeight(100)
        self.resizeDocks(
            [hierarchy_dock, inspector_dock],
            [HIERARCHY_WIDTH, INSPECTOR_WIDTH],
            Qt.Horizontal,
        )
        self.resizeDocks([console_dock], [CONSOLE_HEIGHT], Qt.Vertical)

        # Engine warnings (missing textures, broken scripts, no audio
        # device) already go through `logging`, so routing that here means
        # they surface in the Console with no subsystem changes.
        handler = ConsoleLogHandler(self.console)
        handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
        logging.getLogger("ape").addHandler(handler)
        logging.getLogger("ape").setLevel(logging.INFO)

    def _add_dock(self, title_key: str, widget: QWidget, area) -> QDockWidget:
        dock = QDockWidget(tr(title_key), self)
        self._docks[title_key] = dock
        dock.setWidget(widget)
        dock.setAllowedAreas(Qt.AllDockWidgetAreas)
        self.addDockWidget(area, dock)
        return dock

    def _build_toolbar(self) -> QHBoxLayout:
        self.play_button = QPushButton(tr("toolbar.play"))
        self.play_button.setCheckable(True)
        self.play_button.toggled.connect(self._on_play_toggled)

        layout = QHBoxLayout()
        layout.addStretch()
        layout.addWidget(self.play_button)
        layout.addStretch()
        return layout

    def _build_menu(self) -> None:
        self._preset_actions: list[tuple[QAction, str]] = []
        self.file_menu = self.menuBar().addMenu(tr("menu.file"))
        self._add_action(
            self.file_menu, "menu.file.new_project", self._new_project, "Ctrl+Shift+N"
        )
        self.file_menu.addSeparator()
        self._add_action(self.file_menu, "menu.file.new_scene", self._new_scene, "Ctrl+N")
        self._add_action(self.file_menu, "menu.file.open_scene", self._open_scene, "Ctrl+O")
        self._add_action(self.file_menu, "menu.file.save_scene", self._save_scene, "Ctrl+S")
        self.file_menu.addSeparator()
        self._add_action(self.file_menu, "menu.file.build_game", self._build_game, "Ctrl+B")
        self.file_menu.addSeparator()
        self._add_action(self.file_menu, "menu.file.quit", self.close, "Ctrl+Q")

        self.edit_menu = self.menuBar().addMenu(tr("menu.edit"))
        self._add_action(self.edit_menu, "menu.edit.undo", self._undo, QKeySequence.Undo)
        self._add_action(self.edit_menu, "menu.edit.redo", self._redo, QKeySequence.Redo)
        self.edit_menu.addSeparator()
        self._add_action(
            self.edit_menu, "menu.edit.delete", self.hierarchy.delete_selected, "Del"
        )

        self.object_menu = self.menuBar().addMenu(tr("menu.gameobject"))
        self._add_action(
            self.object_menu,
            "menu.gameobject.create_empty",
            lambda: self.executor.create_object("GameObject"),
        )
        for preset in ("Camera", "SpriteRenderer", "Rigidbody2D"):
            action = QAction(tr("menu.gameobject.create_with", component=preset), self)
            action.triggered.connect(
                lambda _checked=False, name=preset: self._create_with_component(name)
            )
            self.object_menu.addAction(action)
            self._preset_actions.append((action, preset))

        scripts_menu = self.menuBar().addMenu(tr("menu.scripts"))
        self.scripts_menu = scripts_menu
        self._add_action(scripts_menu, "menu.scripts.new_script", self._new_script, "Ctrl+Alt+N")
        scripts_menu.addSeparator()
        self.reload_action = self._add_action(
            scripts_menu, "menu.scripts.reload", self._reload_scripts, "F5"
        )

        self._build_view_menu()

    def _build_view_menu(self) -> None:
        """Theme and Language menus.

        Both are checkable exclusive groups, so the current choice is
        always visible rather than something the user has to remember.
        """
        self.view_menu = self.menuBar().addMenu(tr("menu.view"))

        self.theme_menu = self.view_menu.addMenu(tr("menu.view.theme"))
        self.theme_group = QActionGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_actions: dict[str, QAction] = {}
        for theme_name in ThemeName:
            action = QAction(tr(f"theme.{theme_name.value}"), self)
            action.setCheckable(True)
            action.setChecked(theme_name.value == self.settings.theme)
            action.triggered.connect(
                lambda _checked=False, name=theme_name.value: self.apply_theme(name)
            )
            self.theme_group.addAction(action)
            self.theme_menu.addAction(action)
            self.theme_actions[theme_name.value] = action

        self.language_menu = self.view_menu.addMenu(tr("menu.view.language"))
        self.language_group = QActionGroup(self)
        self.language_group.setExclusive(True)
        self.language_actions: dict[str, QAction] = {}
        for locale in current_localizer().available_locales():
            action = QAction(LANGUAGE_NAMES.get(locale, locale), self)
            action.setCheckable(True)
            action.setChecked(locale == current_localizer().locale)
            action.triggered.connect(
                lambda _checked=False, code=locale: self.apply_language(code)
            )
            self.language_group.addAction(action)
            self.language_menu.addAction(action)
            self.language_actions[locale] = action

    # --- Theme and language ----------------------------------------------------

    def apply_theme(self, theme_name: str, save: bool = True) -> None:
        """Switch the editor theme and persist the choice."""
        theme = get_theme(theme_name)
        self.setStyleSheet(build_stylesheet(theme))
        self.console.apply_theme(theme)
        self._apply_scene_background(theme)

        action = self.theme_actions.get(theme.name.value)
        if action is not None:
            action.setChecked(True)

        self.settings.theme = theme.name.value
        if save:
            self.settings.save(self.application.project_root)
            self.console.log(tr("log.theme_changed", theme=tr(f"theme.{theme.name.value}")))

    def _apply_scene_background(self, theme) -> None:
        """Match the Scene View backdrop to the theme.

        Only cameras still on the previous theme's default are changed; a
        background the user deliberately picked is a game design decision
        and must survive a theme switch.
        """
        scene = self.application.scenes.active_scene
        if scene is None:
            return
        from engine.components.camera import Camera
        from editor.theme import THEMES

        defaults = {t.scene_background for t in THEMES.values()}
        for camera in scene.find_components(Camera):
            if camera.background_color in defaults:
                camera.background_color = theme.scene_background

    def apply_language(self, locale: str) -> None:
        """Switch the editor language live and persist the choice."""
        current_localizer().set_locale(locale)
        self.settings.language = locale
        self.settings.save(self.application.project_root)
        self.retranslate()
        self.console.log(
            tr("log.language_changed", language=LANGUAGE_NAMES.get(locale, locale))
        )

    def retranslate(self) -> None:
        """Re-label every widget after a language change.

        Relabelling in place rather than requiring a restart, because a
        beginner who picks the wrong language would otherwise be stuck in
        a UI they cannot read well enough to change it back.
        """
        self.setWindowTitle(
            tr("app.window_title", project=self.application.config.project_name)
        )
        self.play_button.setText(
            tr("toolbar.stop") if self.scene_view.playing else tr("toolbar.play")
        )

        for menu, key in (
            (self.file_menu, "menu.file"),
            (self.edit_menu, "menu.edit"),
            (self.object_menu, "menu.gameobject"),
            (self.scripts_menu, "menu.scripts"),
            (self.view_menu, "menu.view"),
        ):
            menu.setTitle(tr(key))

        for action, key in self._translatable_actions:
            action.setText(tr(key))
        self.theme_menu.setTitle(tr("menu.view.theme"))
        self.language_menu.setTitle(tr("menu.view.language"))
        for name, action in self.theme_actions.items():
            action.setText(tr(f"theme.{name}"))

        for title, dock in self._docks.items():
            dock.setWindowTitle(tr(title))
        self.bottom_tabs.setTabText(0, tr("panel.console"))
        self.bottom_tabs.setTabText(1, tr("panel.project"))

        self.hierarchy.retranslate()
        self.console.retranslate()
        self.project_panel.retranslate()
        self.inspector.refresh()

    def _add_action(self, menu, title_key: str, handler, shortcut=None) -> QAction:
        """Add a menu action whose label is a translation key."""
        action = QAction(tr(title_key), self)
        if shortcut is not None:
            action.setShortcut(shortcut)
        action.triggered.connect(handler)
        menu.addAction(action)
        self._translatable_actions.append((action, title_key))
        return action

    def _connect_signals(self) -> None:
        self.hierarchy.selection_changed.connect(self.inspector.show_object)
        self.hierarchy.create_prefab_requested.connect(self._create_prefab)
        self.scene_view.object_picked.connect(self._on_object_picked)
        self.application.events.subscribe("scene_changed", self._on_scene_changed)
        self.application.events.subscribe("command_executed", self.console.log_command)

        # Auto-refresh the Project panel (and, for scripts, the Inspector's
        # Add Component list) whenever a script, prefab, or asset is
        # created or changed -- whether that happened through this
        # window's own menus (New Script, Hierarchy > Create Prefab) or
        # through an AI agent's CreateScript/CreatePrefab/ImportAsset tool
        # call, which mutates the project on disk the same way but has no
        # direct reference to this window to refresh it itself. One
        # subscription per event covers every path that emits it, instead
        # of every creation site needing to remember to call refresh().
        self.application.events.subscribe("scripts_reloaded", self._on_scripts_changed)
        self.application.events.subscribe("scripts_loaded", self._on_scripts_changed)
        self.application.events.subscribe("prefabs_changed", self._on_project_files_changed)
        self.application.events.subscribe("assets_changed", self._on_project_files_changed)

    def _on_scripts_changed(self, *args) -> None:
        self.project_panel.refresh()
        self.inspector.refresh()  # newly-defined components affect Add Component

    def _on_project_files_changed(self, *args) -> None:
        self.project_panel.refresh()

    # --- Scene lifecycle --------------------------------------------------------

    def _load_initial_scene(self) -> None:
        """Open the project's first scene, or create an empty starter one."""
        result = self.application.scripts.load_all()
        self.console.log_script_errors(result.errors)
        self.console.log(tr("log.scripts_loaded", summary=str(result)), "info")

        available = self.application.scenes.list_available_scenes()
        if available:
            self.application.scenes.load_scene_by_name(available[0])
            self.console.log(tr("log.scene_opened", name=available[0]))
        else:
            scene = self.application.scenes.create_scene("Untitled")
            scene.audio = self.application.audio
            # A brand new project with a blank screen and no camera is a
            # dead end for a beginner, so seed a working starting point.
            self.executor.set_scene(scene)
            self.executor.create_object("Main Camera")
            self.executor.add_component("Main Camera", "Camera")
            self.console.log(tr("log.scene_created"))

        scene = self.application.scenes.active_scene
        if scene is not None:
            scene.audio = self.application.audio
        self.executor.set_scene(scene)
        self.project_panel.set_project_root(self.application.project_root)
        self._refresh_all()

    def _new_project(self) -> None:
        """Open the Project Wizard, then switch this window to whatever it made.

        Reuses the current window rather than opening a second one: a
        beginner running `ape` for the first time and immediately choosing
        File > New Project should end up looking at their new project, not
        wondering why two editor windows are now open.
        """
        from editor.panels.project_wizard import ProjectWizard

        wizard = ProjectWizard(self.application.project_root.parent, self)
        if wizard.exec() != ProjectWizard.Accepted or wizard.result_project_root is None:
            return

        self.scene_view.set_playing(False)
        self.application.shutdown()

        self.application = Application(wizard.result_project_root, headless=True)
        self.executor = SceneCommandExecutor(
            scene=None,
            registry=self.application.scripts.registry,
            events=self.application.events,
        )
        self.hierarchy.executor = self.executor
        self.inspector.executor = self.executor
        self.scene_view.application = self.application
        self.scene_view.executor = self.executor
        self._connect_signals()
        self._load_initial_scene()
        self.retranslate()

    def _new_scene(self) -> None:
        scene = self.application.scenes.create_scene("Untitled")
        scene.audio = self.application.audio
        self.executor.set_scene(scene)
        self.executor.create_object("Main Camera")
        self.executor.add_component("Main Camera", "Camera")
        self._refresh_all()

    def _open_scene(self) -> None:
        directory = self.application.project_root / "scenes"
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.open_scene"), str(directory), tr("dialog.scene_filter")
        )
        if not path:
            return
        try:
            self.application.scenes.load_scene(path)
        except (FileNotFoundError, ValueError) as exc:
            QMessageBox.warning(self, tr("dialog.open_failed"), str(exc))
            return
        scene = self.application.scenes.active_scene
        scene.audio = self.application.audio
        self.executor.set_scene(scene)
        self.console.log(tr("log.scene_opened", name=Path(path).name))
        self._refresh_all()

    def _save_scene(self) -> None:
        try:
            saved = self.application.scenes.save_active_scene()
        except ValueError as exc:
            QMessageBox.warning(self, tr("dialog.save_failed"), str(exc))
            return
        self.console.log(tr("log.scene_saved", name=saved.name))

    # --- Actions ----------------------------------------------------------------

    def _create_with_component(self, component_type: str) -> None:
        result = self.executor.create_object(component_type)
        if result:
            self.executor.add_component(result.data["object_id"], component_type)

    def _undo(self) -> None:
        self.console.log(str(self.executor.undo()))
        self._refresh_all()

    def _redo(self) -> None:
        self.console.log(str(self.executor.redo()))
        self._refresh_all()

    def _new_script(self) -> None:
        """Create a new Component script and hot-load it immediately.

        The human-usable counterpart to the AI Integration Layer's
        `CreateScript` tool: same destination folder, same immediate load
        so the new component shows up in the Inspector's "Add Component"
        list right away, just triggered from a menu instead of a tool call.
        """
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, tr("dialog.new_script_title"), tr("dialog.new_script_prompt"))
        if not ok or not name.strip():
            return
        name = name.strip()

        if not name.isidentifier():
            QMessageBox.warning(self, tr("dialog.new_script_title"), tr("dialog.new_script_invalid"))
            return

        scripts_dir = self.application.project_root / "scripts"
        target = scripts_dir / f"{name}.py"
        if target.exists():
            QMessageBox.warning(self, tr("dialog.new_script_title"), tr("dialog.new_script_exists"))
            return

        template = (
            "from engine.components.component import Component\n\n\n"
            f"class {name}(Component):\n"
            "    \"\"\"TODO: describe what this component does.\"\"\"\n\n"
            "    serialized_fields = ()\n\n"
            "    def __init__(self) -> None:\n"
            "        super().__init__()\n\n"
            "    def start(self) -> None:\n"
            "        pass\n\n"
            "    def update(self, delta_time: float) -> None:\n"
            "        pass\n"
        )
        try:
            scripts_dir.mkdir(parents=True, exist_ok=True)
            target.write_text(template, encoding="utf-8")
        except OSError as exc:
            self.console.log(tr("log.script_create_failed", error=str(exc)), "error")
            return

        result = self._load_new_script(target)
        if result.errors:
            self.console.log_script_errors(result.errors)
        self.console.log(
            tr("log.script_created", name=name, count=len(result.registered_components))
        )
        # No explicit project_panel.refresh() here: _load_new_script routes
        # through ScriptManager.reload_changed(), which emits
        # "scripts_reloaded" -- the Project panel refreshes itself via that
        # subscription in _connect_signals(), the same path a script
        # created by an AI agent's CreateScript tool (or dropped into the
        # scripts folder externally) also goes through. One refresh path
        # instead of every script-creation site remembering to call it.

    def _load_new_script(self, path):
        """Load a freshly-written script file, emitting scripts_reloaded.

        Deliberately goes through `ScriptManager.reload_changed()` rather
        than `self.application.scripts.loader.load_file()` directly: the
        loader has no event bus and does not know anything about the
        editor, so calling it directly leaves the Project panel showing a
        stale file list until something else happens to trigger a
        refresh. `reload_changed()` naturally picks up the new file (its
        modification time was never tracked, so it reads as "changed")
        and emits the same event a hot-reloaded edit does -- one refresh
        mechanism for "a script changed" covers "a script was created" for
        free, instead of needing a second one.
        """
        return self.application.scripts.reload_changed(
            self.application.scenes.active_scene
        ).load_result

    def _create_prefab(self, object_id: str) -> None:
        """Prompt for a name and save the selected object as a prefab."""
        from PySide6.QtWidgets import QInputDialog

        obj = self.executor.find_object(object_id)
        if obj is None:
            return
        name, ok = QInputDialog.getText(
            self, tr("dialog.create_prefab_title"), tr("dialog.create_prefab_prompt"),
            text=obj.name,
        )
        if not ok or not name.strip():
            return
        name = name.strip()

        prefabs_dir = self.application.project_root / "prefabs"
        if (prefabs_dir / f"{name}.prefab").exists():
            choice = QMessageBox.question(
                self, tr("dialog.create_prefab_title"), tr("dialog.create_prefab_exists")
            )
            if choice != QMessageBox.Yes:
                return

        result = self.executor.create_prefab(object_id, prefabs_dir, name)
        if result.success:
            self.console.log(tr("log.prefab_created", name=name))
            # No explicit project_panel.refresh() here: SceneCommandExecutor
            # .create_prefab() emits "prefabs_changed", and _connect_signals()
            # already refreshes the Project panel on that event -- same
            # reasoning as _new_script's _load_new_script above.
        else:
            QMessageBox.warning(self, tr("dialog.create_prefab_title"), result.message)

    def _edit_script(self, script_path) -> None:
        """Open the Script Editor for one file from the Project panel."""
        dialog = ScriptEditorDialog(
            script_path, self.application.scripts, self.application.scenes.active_scene, self
        )
        dialog.exec()
        self._refresh_all()

    def _build_game(self) -> None:
        """Open the Build Game dialog to export the project as a standalone
        executable -- distinct from the editor's own packaging (`ape.spec`):
        this exports the *game the user is making*, not the editor itself.
        """
        from editor.panels.build_dialog import BuildDialog

        dialog = BuildDialog(self.application.project_root, self)
        dialog.exec()

    def _reload_scripts(self) -> None:
        report = self.application.scripts.reload_all(self.application.scenes.active_scene)
        self.console.log_script_errors(report.load_result.errors)
        self.console.log(tr("log.scripts_reloaded", summary=str(report)))
        self._refresh_all()

    def _on_play_toggled(self, playing: bool) -> None:
        self.play_button.setText(tr("toolbar.stop") if playing else tr("toolbar.play"))
        self.scene_view.set_playing(playing)
        self.console.log(tr("log.play_entered") if playing else tr("log.play_exited"))

    def _on_object_picked(self, object_id: str) -> None:
        self.hierarchy.select_object(object_id)
        self.inspector.show_object(object_id)

    def _on_scene_changed(self, *args) -> None:
        self._refresh_all()

    def _refresh_all(self) -> None:
        self.hierarchy.refresh()
        self.inspector.refresh()
        self.project_panel.refresh()

    def closeEvent(self, event) -> None:
        """Shut the engine down cleanly when the window closes."""
        self.scene_view.set_playing(False)
        self.application.shutdown()
        super().closeEvent(event)
