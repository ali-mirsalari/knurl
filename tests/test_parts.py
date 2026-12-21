import yaml

from knurl import config as cfg, solaar
from knurl.ring import sector, wrap
from knurl.editor import app_matches  # after ring, which selects the GTK version
from knurl.stage import TAG_H, stack_tags
from knurl.keyboard import ICONS, draw_icon, keys as key_rects, slots_for as keyboard_slots
from knurl.models import mouse_model
from knurl.windows import parse_hyprland, parse_sway

RULES = """
---
- Device: MX Master 3S
- MouseGesture: [Mouse Gesture Button, Mouse Up]
- KeyPress: [Super_L, w]
---
- Device: MX Master 3S
- MouseGesture: [Mouse Gesture Button]
- KeyPress: Super_L
---
- Device: MX Master 3S
- Feature: REPROG CONTROLS V4
- Key: [Back Button, pressed]
- KeyPress: XF86_Copy
---
- Device: MX Master 3S
- Feature: THUMB WHEEL
- Test: [thumb_wheel_up, 2]
- KeyPress: [Super_L, equal]
---
- Process: firefox
- KeyPress: a
"""


def test_solaar_import():
    found, steps, skipped = solaar.convert(list(yaml.safe_load_all(RULES)))
    bindings = found["MX Master 3S"]
    assert skipped == 1
    assert bindings["0x00c3"]["gestures"]["up"]["keys"] == ["KEY_LEFTMETA", "KEY_W"]
    assert bindings["0x00c3"]["gestures"]["tap"]["keys"] == ["KEY_LEFTMETA"]
    assert bindings["0x0053"]["keys"] == ["KEY_COPY"]
    assert bindings["thumb_up"]["keys"] == ["KEY_LEFTMETA", "KEY_EQUAL"]
    config = cfg.validate({**cfg.EMPTY, "devices": {"k": {"name": "MX Master 3S"}}})
    assert solaar.merge(config, found, steps) == 3
    assert config["devices"]["k"]["settings"]["thumb_step"] == 2
    cfg.validate(config)


def test_ring_sectors():
    assert [sector(*p) for p in ((0, -90), (90, 0), (0, 90), (-90, 0), (3, 3))] == [0, 2, 4, 6, None]
    assert wrap("Desktop to the right") == ["Desktop to", "the right"]


def test_window_parsers():
    assert parse_hyprland("activewindow>>firefox,Title, with comma") == "firefox"
    assert parse_hyprland("workspace>>2") is None
    assert parse_sway('{"change":"focus","container":{"app_id":"foot"}}') == "foot"


def test_tags_never_overlap():
    tops = stack_tags([100, 110, 115, 390], 400)
    assert all(b - a >= TAG_H for a, b in zip(tops, tops[1:]))
    assert tops[0] >= 0 and tops[-1] + TAG_H <= 400
    assert stack_tags([], 400) == []


def test_application_classes():
    assert app_matches("org.kde.dolphin.desktop") == ["org.kde.dolphin", "dolphin"]
    assert app_matches("firefox.desktop", "Firefox") == ["firefox"]


def test_keyboard_matches_the_mx_keys_s():
    controls = [{"key": f"k{i}", "position": i} for i in range(1, 13)] + [
        {"key": n, "position": 0} for n in ("volup", "calc", "shot", "menu", "lock")]
    slots = keyboard_slots(controls)
    assert slots["k1"] == ("f", 1) and slots["k12"] == ("f", 12)
    assert slots["volup"] == ("f", 13)  # right of F12
    assert [slots[n] for n in ("calc", "shot", "menu", "lock")] == [("pad", i) for i in range(4)]
    drawn = [k[5] for k in key_rects() if k[5]]
    assert set(slots.values()) <= set(drawn) and len(drawn) == len(set(drawn))
    assert sum(1 for k in drawn if k[0] == "switch") == 3


def test_every_key_icon_draws():
    import cairo
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 40, 40)
    for name in set(ICONS.values()) | {"computer", "up", "down", "left", "right"}:
        ctx = cairo.Context(surface)
        draw_icon(ctx, name, 20, 20, 24)


def test_models_and_pins():
    path, spots = mouse_model("MX Master 3S")
    assert path.endswith(".svg") and all(0 < x < 1 and 0 < y < 1 for x, y, _side in spots.values())
    assert mouse_model("M720 Triathlon") is None


def test_every_section_has_a_guide():
    from knurl import guides
    for selected, tab, kind in [("ring", None, None), ("sequences", None, None), ("general", None, None),
                                ("device:m", "bindings", "mouse"), ("device:m", "settings", "mouse"),
                                ("device:k", "bindings", "keyboard"), ("device:k", "settings", "keyboard"),
                                ("device:m", "computers", "mouse"), ("device:k", "device", "keyboard")]:
        title, intro, steps, example = guides.guide_for(selected, tab, kind)
        assert title and intro and steps and example
    assert guides.numbered("sequences", None, None) and not guides.numbered("device:m", "settings", "mouse")


def test_compact_keyboards_use_their_reported_positions():
    from knurl.keyboard import layout_for
    assert layout_for("MX Keys Mini") == layout_for("Logi POP Keys") == "compact"
    assert layout_for("MX Keys S") == layout_for("Wireless Multi-Device Keyboard K780") == "full"
    controls = [{"key": f"k{i}", "position": i} for i in range(1, 15)]
    slots = keyboard_slots(controls, "compact")
    assert slots["k1"] == ("f", 1) and slots["k14"] == ("f", 14)
    drawn = [k[5] for k in key_rects("compact") if k[5]]
    assert set(slots.values()) <= set(drawn) and len(drawn) == len(set(drawn))
    # no key sticks out of the drawing or overlaps the next one in its row
    rows = {}
    for x, y, w, h, *_ in key_rects("compact"):
        assert x + w <= 15.0 + 1e-9
        rows.setdefault(y, []).append((x, x + w))
    for spans in rows.values():
        spans.sort()
        assert all(a[1] <= b[0] + 1e-9 for a, b in zip(spans, spans[1:]))
    # a key with no position has no place on a compact keyboard, so the page lists keys instead
    assert len(keyboard_slots(controls + [{"key": "extra", "position": 0}], "compact")) == 14


def test_generic_mouse_draws_only_the_parts_a_mouse_has():
    from knurl.models import mouse_drawing
    svg, spots = mouse_drawing({"name": "MX Anywhere 3", "kind": "mouse", "thumb_wheel": False,
                                "controls": [{"key": k} for k in ("0x0052", "0x0053", "0x0056", "0x00c4")]})
    assert set(spots) == {"0x0052", "0x0053", "0x0056", "0x00c4"} and svg.startswith("<svg")
    assert "url(#p-grooves-v)" not in svg.split("</defs>")[1]  # no thumb wheel drawn
    svg, spots = mouse_drawing({"name": "MX Master 4", "kind": "mouse", "thumb_wheel": True,
                                "controls": [{"key": k} for k in ("0x0052", "0x00c3", "0x01a0")]})
    assert {"thumb_up", "thumb_down", "0x01a0", "0x00c3"} <= set(spots)
    assert all(0 < x < 1 and 0 < y < 1 for x, y, _s in spots.values())
    assert mouse_drawing({"name": "MX Master 3S", "kind": "mouse", "controls": []})[0].endswith("mx-master-3.svg")
    assert mouse_drawing({"name": "Odd", "kind": "mouse", "controls": [{"key": "0x0999"}]}) is None  # unknown part
    assert mouse_drawing({"name": "MX Ergo", "kind": "trackball", "controls": []}) is None
