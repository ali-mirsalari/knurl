import argparse
import json
import logging
import sys

from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="knurl", description="Configure Logitech mice and keyboards")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("agent", help="run the background agent")
    sub.add_parser("status", help="show devices and who controls them")
    sub.add_parser("ring", help="open the action ring")
    sub.add_parser("import-solaar", help="copy button bindings from Solaar's rules.yaml")
    args = parser.parse_args(argv)
    if args.command == "agent":
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
        from .agent import Agent
        return Agent().run()
    if not args.command:
        from .app import App
        return App().run([])
    from gi.repository import GLib

    from .client import Client
    try:
        return {"status": status, "ring": lambda c: c.call("ShowRing") and 0,
                "import-solaar": import_solaar}[args.command](Client())
    except (GLib.Error, OSError) as error:
        print(f"knurl: {getattr(error, 'message', error)}", file=sys.stderr)
        return 1


def status(client):
    state = client.state()
    print(f"Control: {'Knurl' if state['active'] else state['rival'] or 'paused'}"
          f"   Profile: {state['profile']}   Window: {state['app'] or '-'}")
    for device in state["devices"]:
        battery = device.get("state", {}).get("battery")
        print(f"{device['name']}: {'connected' if device['online'] else 'offline'}"
              + (f", battery {battery['percent']}%" if battery else ""))
    for path, error in state["errors"].items():
        print(f"{path}: {error}")


def import_solaar(client):
    from . import solaar
    imported, steps, skipped = solaar.load()
    config = client.state()["config"]
    count = solaar.merge(config, imported, steps)
    client.call("SetConfig", "(s)", json.dumps(config))
    print(f"Imported {count} bindings" + (f"; {skipped} rules could not be converted" if skipped else ""))


if __name__ == "__main__":
    sys.exit(main())
