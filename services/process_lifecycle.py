"""Gestion limitée aux processus lancés par cette instance de Flask."""


def is_running(process):
    # True désigne une fenêtre détectée mais lancée par une autre application.
    return process is True or (process is not None and process.poll() is None)


def stop_child(process):
    """Une instance externe n'est jamais arrêtée, même lors d'un redémarrage."""
    if process is not True and is_running(process):
        process.terminate()
        process.wait(timeout=5)
