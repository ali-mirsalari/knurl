import json

from knurl import firmware

DEVICES = [
    {"Name": "Bolt Receiver", "Version": "MPR05.03_B0020", "Plugin": "logitech_hidpp",
     "DeviceId": "r", "Flags": ["updatable"]},
    {"Name": "MX KEYS S", "Version": "RBK81.02_B0017", "Plugin": "logitech_hidpp",
     "DeviceId": "k", "Flags": ["updatable"]},
    {"Name": "MX Master 3S", "Version": "RBM22.02_B0009", "Plugin": "logitech_hidpp",
     "DeviceId": "m", "Flags": ["updatable"]},
    {"Name": "System Firmware", "Version": "0.1.2", "Plugin": "uefi_capsule", "DeviceId": "u", "Flags": []},
]


def test_match_by_knurl_firmware_string():
    assert firmware.match(DEVICES, "Wireless Mouse", "RBM 22.02.B0009")["DeviceId"] == "m"


def test_match_by_name_ignores_case_and_spacing():
    assert firmware.match(DEVICES, "MX Keys S", None)["DeviceId"] == "k"


def test_no_match_for_unknown_device():
    assert firmware.match(DEVICES, "MX Anywhere 3", "RBA99.01_B0001") is None


def test_parse_devices_survives_errors():
    assert firmware.parse_devices('{"Error": {"Message": "No releases found"}}') == []
    assert firmware.parse_devices("not json") == []


def test_newest_release_prefers_upgrades():
    text = json.dumps({"Devices": [{"DeviceId": "m", "Releases": [
        {"Version": "RBM22.01_B0005", "Flags": ["is-downgrade"]},
        {"Version": "RBM22.03_B0011", "Flags": ["is-upgrade"]},
    ]}]})
    assert firmware.newest_release(text)["Version"] == "RBM22.03_B0011"


def test_no_release_when_nothing_published():
    assert firmware.newest_release('{"Devices": []}') is None


def test_two_alike_devices_are_never_guessed():
    twins = DEVICES + [dict(DEVICES[2], DeviceId="m2")]
    assert firmware.match(twins, "MX Master 3S", "RBM 22.02.B0009") is None


def test_non_logitech_devices_never_match():
    assert firmware.match(DEVICES, "System Firmware", "0.1.2") is None


def test_same_or_older_release_is_not_offered():
    text = json.dumps({"Devices": [{"Releases": [{"Version": "RBM22.02_B0009", "Flags": []}]}]})
    assert firmware.newest_release(text) is None
