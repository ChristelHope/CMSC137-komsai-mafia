
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope
Module: Client-side Networking

Responsible for connecting to the server, sending
and receiving messages, handling disconnections,
and forwarding server messages to the GUI.
"""

import socket
import threading
import queue

from protocol import (
    DEFAULT_PORT,
    BUFFER_SIZE,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)


class GameClient:
    """Handles client-side TCP communication."""

    # Initialize client attributes
    def __init__(self):
        self.socket = None
        self.is_connected = False
        self.receive_thread = None

        # Thread-safe queue for incoming GUI messages
        self.incoming_messages = queue.Queue()

        # Prevent simultaneous socket writes
        self.send_lock = threading.Lock()

        # Reconstruct incoming TCP messages
        self.message_buffer = MessageBuffer()

    # Establish connection and register player
    def connect(self, host, port, username):
        """Connect to the server and send a JOIN message."""

        # TODO: Implement TCP connection and registration.
        raise NotImplementedError("Connection pending.")

    # Send messages to the server
    def send(self, message):
        """Encode and transmit a message to the server."""

        # TODO: Implement outgoing message transmission.
        raise NotImplementedError("Sending pending.")

    # Receive messages from the server
    def receive_messages(self):
        """Receive server messages in a background thread."""

        # TODO: Implement message reception and decoding.
        raise NotImplementedError("Receiving pending.")

    # Disconnect from the server
    def disconnect(self):
        """Close the connection and release resources."""

        # TODO: Implement safe disconnection.
        raise NotImplementedError("Disconnection pending.")
