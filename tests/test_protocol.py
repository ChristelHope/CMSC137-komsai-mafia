
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope 
Module: Communication Protocol Unit Tests

Tests the shared protocol utilities used by
the client and server.
"""

import unittest

from protocol import (
    encode_message,
    decode_message,
    validate_message,
    MessageBuffer,
    ProtocolError,
    MAX_MESSAGE_SIZE
)


class TestProtocol(unittest.TestCase):

    # TEST 1: Message encoding
    def test_encode_message(self):

        message = {
            "type": "JOIN",
            "username": "Player1"
        }

        encoded = encode_message(message)

        self.assertIsInstance(encoded, bytes)
        self.assertTrue(encoded.endswith(b"\n"))


    # TEST 2: Message decoding
    def test_decode_message(self):

        data = b'{"type":"JOIN","username":"Player1"}\n'

        decoded = decode_message(data)

        self.assertEqual(decoded["type"], "JOIN")
        self.assertEqual(decoded["username"], "Player1")


    # TEST 3: Encoding and decoding together
    def test_round_trip(self):

        original = {
            "type": "CHAT",
            "message": "Hello, Komsai!",
            "round": 1
        }

        encoded = encode_message(original)
        decoded = decode_message(encoded)

        self.assertEqual(original, decoded)


    # TEST 4: Invalid message structure
    def test_invalid_message(self):

        invalid_messages = [
            [],
            {},
            {"type": ""},
            {"type": 123},
            {"username": "Player1"}
        ]

        for message in invalid_messages:
            with self.subTest(message=message):
                with self.assertRaises(ProtocolError):
                    validate_message(message)


    # TEST 5: Invalid JSON
    def test_invalid_json(self):

        data = b'{"type": invalid}'

        with self.assertRaises(ProtocolError):
            decode_message(data)


    # TEST 6: Partial TCP message
    def test_partial_message(self):

        buffer = MessageBuffer()

        first_chunk = b'{"type":"JO'
        second_chunk = b'IN"}\n'

        # First chunk is incomplete.
        result = buffer.feed(first_chunk)

        self.assertEqual(result, [])

        # Second chunk completes the message.
        result = buffer.feed(second_chunk)

        self.assertEqual(len(result), 1)

        decoded = decode_message(result[0])

        self.assertEqual(decoded["type"], "JOIN")


    # TEST 7: Multiple TCP messages in one chunk
    def test_multiple_messages(self):

        buffer = MessageBuffer()

        data = (
            b'{"type":"JOIN"}\n'
            b'{"type":"START_GAME"}\n'
        )

        result = buffer.feed(data)

        self.assertEqual(len(result), 2)

        first = decode_message(result[0])
        second = decode_message(result[1])

        self.assertEqual(first["type"], "JOIN")
        self.assertEqual(second["type"], "START_GAME")


    # TEST 8: Oversized messages
    def test_oversized_message(self):

        message = {
            "type": "CHAT",
            "message": "A" * MAX_MESSAGE_SIZE
        }

        with self.assertRaises(ProtocolError):
            encode_message(message)

        buffer = MessageBuffer()

        with self.assertRaises(ProtocolError):
            buffer.feed(b"A" * (MAX_MESSAGE_SIZE + 1))


if __name__ == "__main__":
    unittest.main()
