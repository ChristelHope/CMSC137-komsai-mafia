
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
    BUFFER_SIZE,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)


class GameClient:
    """
    Manage a player's TCP connection to the game server.

    Handles outgoing messages, background message reception,
    thread synchronization, and connection cleanup.

    Received messages are placed in a thread-safe queue
    for processing by the user interface.
    """
    
    # ==========================================
    # CLIENT INITIALIZATION
    # ==========================================

    def __init__(self):
        self.socket = None
        self.is_connected = False
        self.receive_thread = None

        # Thread-safe queue for incoming messages
        self.incoming_messages = queue.Queue()

        # Locks for thread synchronization
        self.send_lock = threading.Lock()
        self.state_lock = threading.Lock()

        # Buffer for reconstructing TCP messages
        self.message_buffer = MessageBuffer()

    # ==========================================
    # ESTABLISH TCP CONNECTION
    # ==========================================

    def connect(self, host, port, username):
        """
        Connect to the server, send a JOIN message,
        and start the background receiving thread.
        """

        # Validate connection details
        host = host.strip()
        username = username.strip()
        port = int(port)

        if not host:
            raise ValueError("Server IP cannot be empty.")

        if not username:
            raise ValueError("Username cannot be empty.")

        if not 1 <= port <= 65535:
            raise ValueError("Invalid port number.")

        with self.state_lock:

            if self.is_connected:
                raise ConnectionError("Already connected to server.")

            if (
                self.receive_thread is not None
                and self.receive_thread.is_alive()
            ):
                raise ConnectionError(
                    "Previous connection is still closing."
                )

            # Create an IPv4 TCP socket
            client_socket = socket.socket(
                socket.AF_INET,
                socket.SOCK_STREAM
            )

            try:
                # Set connection timeout
                client_socket.settimeout(5)

                # Establish TCP connection
                client_socket.connect((host, port))

                # Send player registration message
                join_message = {
                    "type": "JOIN",
                    "username": username
                }

                client_socket.sendall(
                    encode_message(join_message)
                )

                # Restore blocking mode
                client_socket.settimeout(None)

            except (OSError, ProtocolError):
                client_socket.close()
                raise

            # Reset message buffer
            self.message_buffer = MessageBuffer()

            # Remove events from previous connections
            while True:
                try:
                    self.incoming_messages.get_nowait()
                except queue.Empty:
                    break

            # Store successful connection
            self.socket = client_socket
            self.is_connected = True

            # Create background receiving thread
            self.receive_thread = threading.Thread(
                target=self.receive_messages,
                daemon=True
            )

            self.receive_thread.start()

    # ==========================================
    # SEND MESSAGES TO SERVER
    # ==========================================

    def send(self, message):
        """
        Encode and transmit a message through
        the established TCP connection.
        """

        encoded_message = encode_message(message)

        # Prevent simultaneous socket writes
        with self.send_lock:

            with self.state_lock:

                if not self.is_connected or self.socket is None:
                    raise ConnectionError(
                        "Not connected to server."
                    )

                client_socket = self.socket

            try:
                client_socket.sendall(encoded_message)

            except OSError as error:

                self._close_connection(
                    client_socket,
                    f"Failed to send message: {error}"
                )

                raise ConnectionError(
                    "Failed to send message."
                ) from error

    # ==========================================
    # RECEIVE MESSAGES FROM SERVER
    # ==========================================

    def receive_messages(self):
        """
        Receive and reconstruct incoming TCP messages
        in a background thread.
        """

        with self.state_lock:
            client_socket = self.socket
            message_buffer = self.message_buffer

        if client_socket is None:
            return

        error_message = None

        try:
            while self.is_connected:

                # Receive incoming TCP bytes
                data = client_socket.recv(BUFFER_SIZE)

                # Empty bytes indicate server disconnection
                if not data:
                    break

                # Extract complete messages from buffer
                complete_messages = message_buffer.feed(data)

                for raw_message in complete_messages:

                    # Decode JSON into Python dictionary
                    message = decode_message(raw_message)

                    with self.state_lock:

                        if self.socket is not client_socket:
                            return

                        # Forward message to GUI queue
                        self.incoming_messages.put(message)

        except ProtocolError as error:
            error_message = f"Protocol error: {error}"

        except OSError:
            error_message = "Connection lost."

        finally:
            self._close_connection(
                client_socket,
                error_message
            )

    # ==========================================
    # DISCONNECT FROM SERVER
    # ==========================================

    def disconnect(self):
        """
        Notify the server that the player is leaving
        and terminate the TCP connection.
        """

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

