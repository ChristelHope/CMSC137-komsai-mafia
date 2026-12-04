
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

        with self.state_lock:
            client_socket = self.socket
            receive_thread = self.receive_thread

        if client_socket is None:
            return

        try:
            # Inform server before disconnecting
            self.send({
                "type": "DISCONNECT"
            })

        except (OSError, ProtocolError):
            pass

        finally:
            self._close_connection(client_socket)

        # Wait briefly for receiving thread to finish
        if (
            receive_thread is not None
            and receive_thread.is_alive()
            and receive_thread != threading.current_thread()
        ):
            receive_thread.join(timeout=2)

    # ==========================================
    # INTERNAL CONNECTION CLEANUP
    # ==========================================

    def _close_connection(self, client_socket, error=None):
        """
        Safely close a socket and notify the GUI.

        This helper prevents multiple threads from
        cleaning up the same connection twice.
        """

        with self.state_lock:

            # Ignore already closed or outdated sockets
            if self.socket is not client_socket:
                return

            self.is_connected = False
            self.socket = None

            try:
                client_socket.shutdown(socket.SHUT_RDWR)

            except OSError:
                pass

            finally:
                client_socket.close()

            # Notify GUI of unexpected errors
            if error is not None:
                self.incoming_messages.put({
                    "type": "LOCAL_ERROR",
                    "message": error
                })

            # Notify GUI that connection has ended
            self.incoming_messages.put({
                "type": "LOCAL_DISCONNECTED"
            })

# if __name__ == "__main__":
#     client = GameClient()
#     client.connect("127.0.0.1", 5000, "TestPlayer")
#     print(client.incoming_messages.get(timeout=5))
