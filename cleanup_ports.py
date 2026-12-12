"""Contrôle non destructif des ports du lanceur Windows."""

import argparse
from contextlib import closing
from http.client import HTTPConnection, HTTPException
import json
import socket
import sys
import time


SERVICES = {
    5000: "Flask",
    7000: "AI Decision",
    8002: "OmniParser Official",
    8003: "AI Chat",
    8004: "AI Actions",
}
HOST = "127.0.0.1"


def check_ports(flask_only=False):
    """Tester la liaison TCP exacte, sans rechercher ni arrêter de processus."""
    errors = {}
    for port, service in SERVICES.items():
        if flask_only and port != 5000:
            continue
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                elif sys.platform == "linux":
                    # Les serveurs HTTP Python peuvent redémarrer pendant TIME_WAIT.
                    # Un serveur encore à l'écoute reste un conflit sous Linux.
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((HOST, port))
        except OSError as exc:
            errors[port] = f"{service} ({HOST}:{port}) : {exc}"
    return errors


def flask_ready():
    """Seule la réponse de santé de cette application autorise la suite."""
    try:
        with closing(HTTPConnection(HOST, 5000, timeout=1)) as connection:
            connection.request("GET", "/health")
            response = connection.getresponse()
            if response.status != 200:
                return False
            data = json.loads(response.read(4096))
            return (isinstance(data, dict) and data.get("service") == "monopoly-ia"
                    and data.get("status") == "healthy")
    except (OSError, HTTPException, ValueError):
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--flask-only", action="store_true", help="Mode minimal")
    modes.add_argument("--wait-ui", action="store_true", help="Attendre Flask après le lancement")
    args = parser.parse_args(argv)
    if args.wait_ui:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if flask_ready():
                return 0
            time.sleep(0.5)
        print("Flask ne répond pas sur le port 5000. Consultez le terminal Flask.")
        return 1

    errors = check_ports(args.flask_only)
    for message in errors.values():
        print(message)
    if errors:
        print("Ports indisponibles. Fermez les services concernés avant de relancer.")
        return 1
    print("Ports disponibles.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
