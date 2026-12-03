
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope
Module: Shared Communication Protocol

Provides shared utilities for encoding, decoding,
validating, and reconstructing JSON messages over TCP.

Used by both client.py and server.py.
"""

import json


# ==================================================
# 1. SHARED NETWORK CONFIGURATION
# ==================================================

DEFAULT_PORT = 5000
SERVER_HOST = "0.0.0.0"
LOCAL_HOST = "127.0.0.1"

BUFFER_SIZE = 4096
MAX_MESSAGE_SIZE = 65536

ENCODING = "utf-8"
DELIMITER = b"\n"

MIN_PLAYERS = 5
MAX_PLAYERS = 10


# ==================================================
# 2. CUSTOM PROTOCOL EXCEPTION
# ==================================================

class ProtocolError(ValueError):
    """Raised when a message violates the protocol."""
    pass


# ==================================================
# 3. BASIC MESSAGE VALIDATION
# ==================================================

def validate_message(message):
    """Check whether a message has a valid structure."""

    if not isinstance(message, dict):
        raise ProtocolError("Message must be a dictionary.")

    message_type = message.get("type")

    if not isinstance(message_type, str):
        raise ProtocolError("Message type must be a string.")

    if not message_type.strip():
        raise ProtocolError("Message type cannot be empty.")


# ==================================================
# 4. MESSAGE ENCODING
# ==================================================

def encode_message(message):
    """
    Convert a Python dictionary into UTF-8 JSON bytes.

    A newline delimiter is appended to identify
    the end of each message in the TCP byte stream.
    """

    validate_message(message)

    try:
        encoded = json.dumps(
            message,
            ensure_ascii=False,
            allow_nan=False
        ).encode(ENCODING)

    except (TypeError, ValueError, UnicodeError) as error:
        raise ProtocolError(
            "Unable to encode message."
        ) from error

    if len(encoded) > MAX_MESSAGE_SIZE:
        raise ProtocolError("Message exceeds maximum size.")

    return encoded + DELIMITER


# ==================================================
# 5. MESSAGE DECODING
# ==================================================

def reject_invalid_constant(value):
    """Reject non-standard JSON numeric constants."""

    raise ProtocolError(f"Invalid JSON constant: {value}")


def decode_message(data):
    """
    Convert one complete JSON message into a
    Python dictionary.

    Accepts a message with or without its final
    newline delimiter.
    """

    if data.endswith(DELIMITER):
        data = data[:-1]

    if len(data) > MAX_MESSAGE_SIZE:
        raise ProtocolError("Message exceeds maximum size.")

    try:
        message = json.loads(
            data.decode(ENCODING),
            parse_constant=reject_invalid_constant
        )

    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProtocolError(
            "Invalid JSON message."
        ) from error

    validate_message(message)

    return message


# ==================================================
# 6. TCP MESSAGE BUFFER
# ==================================================

class MessageBuffer:
    """
    Reconstruct complete messages from incoming
    TCP bytes.

    Each socket connection must maintain its own
    MessageBuffer instance.
    """

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        """
        Add received bytes to the buffer.

        Return complete raw messages while retaining
        incomplete messages for the next recv() call.
        """

        self.buffer.extend(data)

        messages = []

        while True:

            # Find the end of the next message.
            delimiter_index = self.buffer.find(DELIMITER)

            # Wait for more data if no newline exists.
            if delimiter_index == -1:
                break

            if delimiter_index > MAX_MESSAGE_SIZE:
                raise ProtocolError(
                    "Message exceeds maximum size."
                )

            # Extract the complete message.
            message = bytes(
                self.buffer[:delimiter_index]
            )

            # Remove the extracted message and delimiter.
            del self.buffer[:delimiter_index + 1]

            messages.append(message)

        # Prevent incomplete messages from growing
        # beyond the allowed maximum size.
        if len(self.buffer) > MAX_MESSAGE_SIZE:
            raise ProtocolError(
                "Incomplete message exceeds maximum size."
            )

        return messages
