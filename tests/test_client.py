
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Module: Client-side Networking Tests

Tests client initialization, TCP communication,
message handling, and connection termination.
"""

import socket
import threading
import queue
import unittest

from client import GameClient

from protocol import (
    LOCAL_HOST,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)


# ==========================================
# CLIENT INITIALIZATION TESTS
# ==========================================

class TestClientInitialization(unittest.TestCase):

    def test_initial_connection_state(self):
        client = GameClient()

        self.assertFalse(client.is_connected)
        self.assertIsNone(client.socket)
        self.assertIsNone(client.receive_thread)

    def test_incoming_message_queue(self):
        client = GameClient()

        self.assertIsInstance(
            client.incoming_messages,
            queue.Queue
        )

        self.assertTrue(
            client.incoming_messages.empty()
        )

    def test_message_buffer(self):
        client = GameClient()

        self.assertIsInstance(
            client.message_buffer,
            MessageBuffer
        )


# ==========================================
# CLIENT NETWORKING TESTS
# ==========================================

class TestClientNetworking(unittest.TestCase):

    def setUp(self):
        """Prepare an independent TCP test server."""

        self.client = GameClient()

        self.server_socket = socket.socket(
            socket.AF_INET,
            socket.SOCK_STREAM
        )

        # Let the OS assign an available port
        self.server_socket.bind((LOCAL_HOST, 0))
        self.server_socket.listen(1)
        self.server_socket.settimeout(5)

        self.port = self.server_socket.getsockname()[1]

        self.peer_socket = None
        self.reader = None

    def tearDown(self):
        """Release resources after each test."""

        try:
            self.client.disconnect()
        finally:
            if self.reader is not None:
                self.reader.close()

            if self.peer_socket is not None:
                self.peer_socket.close()

            self.server_socket.close()

    def connect_client(self):
        """Connect the client to the test server."""

        self.client.connect(
            LOCAL_HOST,
            self.port,
            "TestPlayer"
        )

        self.peer_socket, _ = self.server_socket.accept()
        self.peer_socket.settimeout(5)

        self.reader = self.peer_socket.makefile("rb")

        return self.read_client_message()

    def read_client_message(self):
        """Read one complete client message."""

        return decode_message(self.reader.readline())

    # Test TCP connection and JOIN registration
    def test_connection_and_join(self):

        message = self.connect_client()

        self.assertTrue(self.client.is_connected)

        self.assertEqual(message, {
            "type": "JOIN",
            "username": "TestPlayer"
        })

    # Test outgoing message transmission
    def test_send_message(self):

        self.connect_client()

        message = {
            "type": "CHAT",
            "message": "Hello Komsai!",
            "round": 1
        }

        self.client.send(message)

        self.assertEqual(
            self.read_client_message(),
            message
        )

    # Test incoming message reception
    def test_receive_message(self):

        self.connect_client()

        response = {
            "type": "WELCOME",
            "player_id": "p1"
        }

        self.peer_socket.sendall(
            encode_message(response)
        )

        received = self.client.incoming_messages.get(
            timeout=5
        )

        self.assertEqual(received, response)

    # Test fragmented TCP messages
    def test_partial_message(self):

        self.connect_client()

        response = {
            "type": "WELCOME",
            "player_id": "p1"
        }

        encoded = encode_message(response)

        # Transmit one message in separate chunks
        self.peer_socket.sendall(encoded[:10])
        self.peer_socket.sendall(encoded[10:])

        received = self.client.incoming_messages.get(
            timeout=5
        )

        self.assertEqual(received, response)

    # Test multiple messages in one transmission
    def test_multiple_messages(self):

        self.connect_client()

        first = {
            "type": "WELCOME",
            "player_id": "p1"
        }

        second = {
            "type": "ANNOUNCEMENT",
            "message": "Welcome to the lobby!"
        }

        self.peer_socket.sendall(
            encode_message(first)
            + encode_message(second)
        )

        self.assertEqual(
            self.client.incoming_messages.get(timeout=5),
            first
        )

        self.assertEqual(
            self.client.incoming_messages.get(timeout=5),
            second
        )

    # Test server-generated error responses
    def test_server_error_response(self):

        self.connect_client()

        response = {
            "type": "ERROR",
            "code": "INVALID_ACTION",
            "message": "Invalid action."
        }

        self.peer_socket.sendall(
            encode_message(response)
        )

        self.assertEqual(
            self.client.incoming_messages.get(timeout=5),
            response
        )

        self.assertTrue(self.client.is_connected)

    # Test intentional client disconnection
    def test_disconnect(self):

        self.connect_client()

        self.client.disconnect()

        self.assertFalse(self.client.is_connected)
        self.assertIsNone(self.client.socket)

        self.assertEqual(
            self.read_client_message(),
            {"type": "DISCONNECT"}
        )

        self.assertEqual(
            self.client.incoming_messages.get(timeout=5),
            {"type": "LOCAL_DISCONNECTED"}
        )

    # Test unexpected server disconnection
    def test_server_disconnection(self):

        self.connect_client()

        self.peer_socket.shutdown(socket.SHUT_RDWR)
        self.peer_socket.close()

        self.assertEqual(
            self.client.incoming_messages.get(timeout=5),
            {"type": "LOCAL_DISCONNECTED"}
        )

        self.assertFalse(self.client.is_connected)

    # Test sending without an active connection
    def test_send_without_connection(self):

        with self.assertRaises(ConnectionError):

            self.client.send({
                "type": "START_GAME"
            })

    # Test invalid connection details
    def test_invalid_connection_details(self):

        with self.assertRaises(ValueError):
            self.client.connect("", 5000, "TestPlayer")

        with self.assertRaises(ValueError):
            self.client.connect(LOCAL_HOST, 5000, "")

        with self.assertRaises(ValueError):
            self.client.connect(LOCAL_HOST, 70000, "TestPlayer")


if __name__ == "__main__":
    unittest.main()
