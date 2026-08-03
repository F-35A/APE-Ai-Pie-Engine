from engine.components.tilemap import Tilemap


def test_defaults() -> None:
    tilemap = Tilemap()
    assert tilemap.tileset_path == ""
    assert len(tilemap) == 0
    assert tilemap.bounds is None


def test_set_and_get_tile() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((2, 3), 5)
    assert tilemap.get_tile((2, 3)) == 5
    assert tilemap.get_tile((0, 0)) is None


def test_overwriting_a_cell_replaces_it() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((0, 0), 1)
    tilemap.set_tile((0, 0), 2)
    assert tilemap.get_tile((0, 0)) == 2
    assert len(tilemap) == 1


def test_erase_tile() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((0, 0), 1)
    tilemap.erase_tile((0, 0))
    assert tilemap.get_tile((0, 0)) is None
    assert len(tilemap) == 0


def test_erase_empty_cell_is_a_no_op() -> None:
    tilemap = Tilemap()
    tilemap.erase_tile((9, 9))  # must not raise
    assert len(tilemap) == 0


def test_clear() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((0, 0), 1)
    tilemap.set_tile((1, 1), 2)
    tilemap.clear()
    assert len(tilemap) == 0


def test_fill_rect() -> None:
    tilemap = Tilemap()
    tilemap.fill_rect((0, 0), (2, 1), 7)
    assert len(tilemap) == 6
    assert all(tilemap.get_tile((x, y)) == 7 for x in range(3) for y in range(2))


def test_contains_and_iter() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((1, 1), 1)
    tilemap.set_tile((2, 2), 1)
    assert (1, 1) in tilemap
    assert (5, 5) not in tilemap
    assert set(tilemap) == {(1, 1), (2, 2)}


def test_bounds() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((-3, 5), 1)
    tilemap.set_tile((4, -2), 1)
    assert tilemap.bounds == ((-3, -2), (4, 5))


def test_items() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((0, 0), 3)
    assert dict(tilemap.items()) == {(0, 0): 3}


def test_serialization_round_trip() -> None:
    tilemap = Tilemap(tileset_path="assets/tiles.png", tile_width=16, tile_height=16)
    tilemap.set_tile((0, 0), 1)
    tilemap.set_tile((-2, 3), 4)

    data = tilemap.to_dict()
    restored = Tilemap()
    restored.apply_dict(data)

    assert restored.tileset_path == "assets/tiles.png"
    assert restored.tile_width == 16
    assert restored.get_tile((0, 0)) == 1
    assert restored.get_tile((-2, 3)) == 4
    assert len(restored) == 2


def test_serialized_tiles_are_json_safe_and_sorted() -> None:
    tilemap = Tilemap()
    tilemap.set_tile((5, 5), 1)
    tilemap.set_tile((0, 0), 1)

    data = tilemap.to_dict()

    assert data["properties"]["tiles"] == [[0, 0, 1], [5, 5, 1]]


def test_apply_dict_replaces_not_merges() -> None:
    """Reloading a scene must not leave stale tiles from a prior state."""
    tilemap = Tilemap()
    tilemap.set_tile((9, 9), 99)

    tilemap.apply_dict({"properties": {"tiles": [[0, 0, 1]]}})

    assert tilemap.get_tile((9, 9)) is None
    assert tilemap.get_tile((0, 0)) == 1
