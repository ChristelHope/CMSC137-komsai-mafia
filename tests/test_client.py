
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope
Module: Client-side Networking Unit Tests

Tests client initialization, socket communication,
message handling, and disconnection.
"""

import unittest
import queue

from client import GameClient
from protocol import MessageBuffer


class TestClient(unittest.TestCase):

    # TEST 1: Initial connection state
    def test_initial_connection_state(self):

        client = GameClient()

        self.assertFalse(client.is_connected)
        self.assertIsNone(client.socket)
        self.assertIsNone(client.receive_thread)


    # TEST 2: Incoming message queue
    def test_incoming_message_queue(self):

        client = GameClient()

        self.assertIsInstance(
            client.incoming_messages,
            queue.Queue
        )

        self.assertTrue(
            client.incoming_messages.empty()
        )


    # TEST 3: Message buffer initialization
    def test_message_buffer(self):

        client = GameClient()

        self.assertIsInstance(
            client.message_buffer,
            MessageBuffer
        )


    # ==============================================
    # FUTURE CLIENT NETWORKING TESTS
    # ==============================================

    # TODO 1: Test successful server connection.

    # TODO 2: Test failed server connection.

    # TODO 3: Test automatic JOIN message.

    # TODO 4: Test outgoing message transmission.

    # TODO 5: Test incoming message reception.

    # TODO 6: Test partial and combined TCP messages.

    # TODO 7: Test incoming message queue handling.

    # TODO 8: Test intentional disconnection.

    # TODO 9: Test unexpected server disconnection.

    # TODO 10: Test connection error handling.


if __name__ == "__main__":
    unittest.main()
