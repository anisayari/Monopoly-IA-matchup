"""Tests sans émulateur, réseau, fenêtre Windows ou processus réel."""

from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import Mock, patch

import cleanup_ports
from services.process_lifecycle import is_running, stop_child


class PortTests(TestCase):
    @patch("cleanup_ports.sys")
    @patch("cleanup_ports.socket")
    def test_linux_matches_server_reuse_but_still_reports_busy_ports(self, network, system):
        system.platform = "linux"
        del network.SO_EXCLUSIVEADDRUSE
        probe = network.socket.return_value.__enter__.return_value
        probe.bind.side_effect = [None, OSError("listening")]
        self.assertEqual(cleanup_ports.check_ports(flask_only=True), {})
        probe.setsockopt.assert_called_once_with(
            network.SOL_SOCKET, network.SO_REUSEADDR, 1
        )
        self.assertEqual(list(cleanup_ports.check_ports(flask_only=True)), [5000])

    @patch("cleanup_ports.socket")
    def test_windows_probe_remains_exclusive(self, network):
        probe = network.socket.return_value.__enter__.return_value
        self.assertEqual(cleanup_ports.check_ports(flask_only=True), {})
        probe.setsockopt.assert_called_once_with(
            network.SOL_SOCKET, network.SO_EXCLUSIVEADDRUSE, 1
        )

    @patch("cleanup_ports.socket.socket")
    def test_exact_ports_and_socket_release(self, socket):
        probe = socket.return_value.__enter__.return_value
        probe.bind.side_effect = [None, None, OSError("occupied"), None, None]
        errors = cleanup_ports.check_ports()
        self.assertEqual(list(errors), [8002])
        self.assertEqual([call.args[0] for call in probe.bind.call_args_list], [
            ("127.0.0.1", port) for port in (5000, 7000, 8002, 8003, 8004)
        ])
        self.assertEqual(socket.return_value.__exit__.call_count, 5)

    @patch("cleanup_ports.socket.socket")
    def test_minimal_mode_stops_on_conflict(self, socket):
        probe = socket.return_value.__enter__.return_value
        probe.bind.side_effect = PermissionError("restricted")
        with redirect_stdout(StringIO()):
            self.assertEqual(cleanup_ports.main(["--flask-only"]), 1)
        probe.bind.assert_called_once_with(("127.0.0.1", 5000))

    @patch("cleanup_ports.HTTPConnection")
    def test_health_must_belong_to_this_application(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [
            b"<html>not ready",
            b'{"service":"different","status":"healthy"}',
            b'{"service":"monopoly-ia","status":"healthy"}',
        ]
        self.assertFalse(cleanup_ports.flask_ready())
        self.assertFalse(cleanup_ports.flask_ready())
        self.assertTrue(cleanup_ports.flask_ready())
        self.assertEqual(connection.return_value.close.call_count, 3)

    @patch("cleanup_ports.time.monotonic", side_effect=[0, 0, 31])
    @patch("cleanup_ports.time.sleep")
    @patch("cleanup_ports.flask_ready", return_value=False)
    def test_timeout(self, ready, sleep, clock):
        with redirect_stdout(StringIO()):
            self.assertEqual(cleanup_ports.main(["--wait-ui"]), 1)
        ready.assert_called_once()


class ProcessTests(TestCase):
    def test_external_process_and_empty_slot_have_no_process_handle(self):
        self.assertTrue(is_running(True))
        self.assertFalse(is_running(None))
        stop_child(True)
        stop_child(None)

    def test_only_running_owned_child_is_stopped(self):
        child = Mock()
        child.poll.return_value = None
        stop_child(child)
        child.poll.return_value = 0
        stop_child(child)
        child.terminate.assert_called_once_with()
        child.wait.assert_called_once_with(timeout=5)
