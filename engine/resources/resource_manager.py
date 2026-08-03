"""Resource loading and caching.

Assets are addressed by **project-relative paths** ("assets/player.png"),
never absolute ones. This matters for three reasons: scene files stay
portable between machines, an AI agent can reference assets without
knowing the user's filesystem layout, and the editor's Asset Browser has a
stable identifier to work with.

Textures and audio clips share one cache and one path-resolution policy,
kept in this single class rather than split per asset type. Fonts and other
asset kinds slot in the same way.

Every loader follows the same contract: **a missing or broken asset returns
None and logs, rather than raising.** A typo in a sprite path should leave a
visible placeholder and a Console message, not crash the game -- and the
same reasoning applies to sound. Failures are also remembered so a broken
path is not retried on every frame.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from engine.audio.audio_backend import AudioBackend, AudioClip
from engine.rendering.color import Color
from engine.rendering.renderer import Renderer, Texture

logger = logging.getLogger("ape.resources")


class ResourceManager:
    """Loads assets from a project folder and caches them by relative path.

    Args:
        project_root: The project directory that relative paths resolve
            against.
        renderer: Used to perform the actual backend-specific loading.
            May be None in tests that never load a real image.
    """

    def __init__(
        self,
        project_root: Path | str,
        renderer: Optional[Renderer] = None,
        audio_backend: Optional[AudioBackend] = None,
    ) -> None:
        self.project_root = Path(project_root)
        self.renderer = renderer
        self.audio_backend = audio_backend
        self._textures: dict[str, Texture] = {}
        self._audio_clips: dict[str, AudioClip] = {}
        self._failed_paths: set[str] = set()

    def resolve(self, relative_path: str) -> Path:
        """Convert a project-relative path to an absolute filesystem path."""
        return self.project_root / relative_path

    def load_texture(self, relative_path: str) -> Optional[Texture]:
        """Load (or return a cached) texture for a project-relative path.

        Returns None if the path is empty, the file is missing, or the file
        could not be decoded. Returning None rather than raising is
        deliberate: a missing sprite should leave a visible placeholder in
        the game and an error in the Console, not crash the whole project.
        Repeat failures are remembered so a broken path is not retried on
        every frame.
        """
        if not relative_path:
            return None
        cached = self._textures.get(relative_path)
        if cached is not None:
            return cached
        if relative_path in self._failed_paths:
            return None
        if self.renderer is None:
            return None

        absolute = self.resolve(relative_path)
        try:
            texture = self.renderer.load_texture(absolute)
        except (FileNotFoundError, ValueError) as exc:
            logger.warning("Could not load texture '%s': %s", relative_path, exc)
            self._failed_paths.add(relative_path)
            return None

        self._textures[relative_path] = texture
        return texture

    def create_placeholder_texture(
        self, width: int = 32, height: int = 32, color: Color | None = None
    ) -> Optional[Texture]:
        """Create an in-memory solid-color texture, mainly for tests."""
        if self.renderer is None:
            return None
        return self.renderer.create_blank_texture(
            width, height, color if color is not None else Color.white()
        )

    def load_audio_clip(self, relative_path: str) -> Optional[AudioClip]:
        """Load (or return a cached) audio clip for a project-relative path.

        Returns None if the path is empty, the file is missing, or it could
        not be decoded -- see the module docstring on why this does not
        raise. Sound effects are cached because the same clip is typically
        played hundreds of times; music is streamed by the AudioSystem
        instead, since tracks are large and only one plays at once.
        """
        if not relative_path:
            return None
        cached = self._audio_clips.get(relative_path)
        if cached is not None:
            return cached
        if relative_path in self._failed_paths:
            return None
        if self.audio_backend is None:
            return None

        absolute = self.resolve(relative_path)
        try:
            clip = self.audio_backend.load_clip(absolute)
        except (FileNotFoundError, ValueError) as exc:
            logger.warning("Could not load audio '%s': %s", relative_path, exc)
            self._failed_paths.add(relative_path)
            return None

        self._audio_clips[relative_path] = clip
        return clip

    def is_cached(self, relative_path: str) -> bool:
        """Whether an asset for this path is already in the cache."""
        return relative_path in self._textures or relative_path in self._audio_clips

    def clear_cache(self) -> None:
        """Drop all cached assets, including remembered failures.

        Called when a project is closed, and by the editor when the user
        re-imports assets so a corrected file is picked up.
        """
        self._textures.clear()
        self._audio_clips.clear()
        self._failed_paths.clear()

    def __repr__(self) -> str:
        cached = len(self._textures) + len(self._audio_clips)
        return f"<ResourceManager root='{self.project_root}' cached={cached}>"
