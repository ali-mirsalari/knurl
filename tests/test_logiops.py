from knurl import logiops

SAMPLE = """
// a comment
devices: (
{
  name: "MX Master 3S";
  dpi: 1600;
  smartshift: { on: true; threshold: 30; };
  hiresscroll: { hires: true; invert: false; target: false; };
  thumbwheel: {
    divert: true; invert: true;
    right: { mode: "OnInterval"; interval: 3; action: { type: "Keypress"; keys: ["KEY_VOLUMEUP"]; }; };
    left: { mode: "OnInterval"; interval: 3; action: { type: "Keypress"; keys: ["KEY_VOLUMEDOWN"]; }; };
  };
  buttons: (
    { cid: 0xc3; action = { type: "Gestures"; gestures: (
        { direction: "Up"; mode: "OnRelease"; action = { type: "Keypress"; keys: ["KEY_LEFTMETA", "KEY_W"]; }; },
        { direction: "Down"; mode: "OnInterval"; interval: 50; action = { type: "Keypress"; keys: ["KEY_A"]; }; },
        { direction: "None"; mode: "OnRelease"; action = { type: "Keypress"; keys: ["KEY_LEFTMETA"] } }
    ); }; },
    { cid: 0xc4; action = { type = "ToggleSmartshift"; }; },  # wheel mode
    { cid: 0x53; action = { type: "CycleDPI"; dpis: [400, 800]; }; },
    { cid: 0x56; action = { type: "Keypress"; keys: ["KEY_PASTE"]; }; }
  );
});
"""


def test_parse_handles_comments_hex_and_nesting():
    data = logiops.parse(SAMPLE)
    device = data["devices"][0]
    assert device["buttons"][0]["cid"] == 0xC3 and device["smartshift"]["threshold"] == 30


def test_convert_maps_what_knurl_can_do_and_counts_the_rest():
    bindings, settings, skipped = logiops.convert(logiops.parse(SAMPLE))
    mouse = bindings["MX Master 3S"]
    assert mouse["0x00c3"]["gestures"] == {"up": {"type": "keys", "keys": ["KEY_LEFTMETA", "KEY_W"]},
                                           "tap": {"type": "keys", "keys": ["KEY_LEFTMETA"]}}
    assert mouse["0x00c4"] == {"type": "ratchet"} and mouse["0x0056"]["keys"] == ["KEY_PASTE"]
    assert mouse["thumb_up"]["keys"] == ["KEY_VOLUMEUP"] and mouse["thumb_down"]["keys"] == ["KEY_VOLUMEDOWN"]
    assert "0x0053" not in mouse and skipped == 2  # CycleDPI and the OnInterval gesture
    assert settings["MX Master 3S"] == {"thumb_step": 3, "thumb_invert": True, "dpi": 1600, "ratchet": True,
                                        "smartshift": 30, "wheel_invert": False, "smooth": True}


def test_merge_matches_devices_by_name():
    config = {"devices": {"abc": {"name": "MX Master 3S"}}, "profiles": [{"bindings": {}}]}
    bindings, settings, _ = logiops.convert(logiops.parse(SAMPLE))
    assert logiops.merge(config, bindings, settings) == 5
    assert config["devices"]["abc"]["settings"]["dpi"] == 1600
