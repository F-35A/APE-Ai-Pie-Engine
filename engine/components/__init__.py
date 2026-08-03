"""Built-in components.

Importing this package registers every built-in component in the shared
`component_registry`. That matters because registration happens as an
import side effect: a component class that is never imported does not
exist as far as the registry is concerned, so it would be missing from the
editor's Add Component menu, unresolvable when loading a scene that uses
it, and invisible to the AI Integration Layer.

Importing them here, in one place, means "the built-ins are always
available" is guaranteed rather than dependent on which modules some other
part of the engine happened to touch first.
"""

from engine.components.animator import Animator
from engine.components.audio_source import AudioSource
from engine.components.button import Button
from engine.components.camera import Camera
from engine.components.canvas import Canvas
from engine.components.collider2d import (
    BoxCollider2D,
    CircleCollider2D,
    Collider2D,
)
from engine.components.component import Component
from engine.components.grid import Grid
from engine.components.rect_transform import RectTransform
from engine.components.registry import ComponentRegistry, component_registry
from engine.components.rigidbody2d import BodyType, Rigidbody2D
from engine.components.sprite_renderer import SpriteRenderer
from engine.components.tilemap import Tilemap
from engine.components.tilemap_collider2d import TilemapCollider2D
from engine.components.tilemap_renderer import TilemapRenderer
from engine.components.transform import Transform
from engine.components.ui_image import UIImage
from engine.components.ui_text import UIText

__all__ = [
    "Animator",
    "AudioSource",
    "BodyType",
    "BoxCollider2D",
    "Button",
    "Camera",
    "Canvas",
    "CircleCollider2D",
    "Collider2D",
    "Component",
    "ComponentRegistry",
    "Grid",
    "RectTransform",
    "Rigidbody2D",
    "SpriteRenderer",
    "Tilemap",
    "TilemapCollider2D",
    "TilemapRenderer",
    "Transform",
    "UIImage",
    "UIText",
    "component_registry",
]
