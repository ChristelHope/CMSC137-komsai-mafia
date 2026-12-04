
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Module: Mock Server for Client Testing

Simulates basic server responses to test the
client-side networking module independently.

For testing purposes only.
"""

import socket

from protocol import (
    LOCAL_HOST,
    BUFFER_SIZE,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)

# Use a separate port to avoid conflicts
# with the actual game server.
TEST_PORT = 5001


def run_mock_server():

    # Create an IPv4 TCP server socket
    with socket.socket(
        socket.AF_INET,
        socket.SOCK_STREAM
    ) as server_socket:

        server_socket.bind((LOCAL_HOST, TEST_PORT))
        server_socket.listen(1)

        print("=== MOCK SERVER ===")
        print(f"Listening on {LOCAL_HOST}:{TEST_PORT}")
        print("Waiting for client connection...")

        # Accept one client connection
        client_socket, address = server_socket.accept()

        with client_socket:

            print(f"Client connected: {address}")

            message_buffer = MessageBuffer()
            registered = False
            username = None

            try:
                while True:

                    # Receive incoming TCP data
                    data = client_socket.recv(BUFFER_SIZE)

                    if not data:
                        print("Client connection closed.")
                        break

                    # Reconstruct complete messages
                    messages = message_buffer.feed(data)

                    for raw_message in messages:

                        message = decode_message(raw_message)

                        print(f"Received: {message}")

                        message_type = message["type"]

                        # Handle player registration
                        if message_type == "JOIN" and not registered:

                            username = message["username"]
                            registered = True

                            response = {
                                "type": "WELCOME",
                                "player_id": "p1"
                            }

                        # Handle simulated chat messages
                        elif message_type == "CHAT" and registered:

                            response = {
                                "type": "CHAT",
                                "player_id": "p1",
                                "username": username,
                                "message": message["message"],
                                "round": message["round"]
                            }

                        # Handle player disconnection
                        elif message_type == "DISCONNECT":

                            print("Player disconnected.")
                            return

                        # Handle unsupported messages
                        else:

                            response = {
                                "type": "ERROR",
                                "code": "INVALID_ACTION",
                                "message": "Unsupported mock server action."
                            }

                        # Encode and send the response
                        client_socket.sendall(
                            encode_message(response)
                        )

                        print(f"Sent: {response}")

            except (OSError, ProtocolError, KeyError) as error:
                print(f"Server error: {error}")

            finally:
                print("Mock server session ended.")


if __name__ == "__main__":
    run_mock_server()
