
# Client Integration Guide

## HELL WEEK: Who Didn't Shower?

CMSC 137 - Laboratory Exercise 6

Author: Ong, Christel Hope
Module: Client-side Networking

---

## 1. Overview

The client.py module handles client-side TCP communication
between the player's application and the game server.

It separates networking responsibilities from the graphical
user interface and game logic.

Implemented features:

- IPv4 TCP socket connection
- Player registration through JOIN messages
- JSON message encoding and decoding
- Newline-delimited message framing
- TCP message buffering
- Background message receiving thread
- Thread-safe outgoing message transmission
- Thread-safe incoming message queue
- Connection error handling
- Socket cleanup and disconnection

The client does not determine game outcomes, assign roles,
validate game rules, or control game phases. These are
the responsibilities of the server and game logic modules.

---

## 2. Module Dependencies

The client uses Python standard library modules:

- socket
- threading
- queue

It also uses the shared protocol.py module.

No additional third-party packages are required for
client-side networking.

---

## 3. GameClient Interface

Import and initialize the client:

```python
from client import GameClient

client = GameClient()
```

### Available Methods and Attributes

| Interface | Description |
|---|---|
| connect(host, port, username) | Establishes a TCP connection and sends a JOIN message. |
| send(message) | Sends a dictionary as an encoded JSON message. |
| disconnect() | Sends DISCONNECT when possible and closes the connection. |
| is_connected | Indicates whether the client considers its TCP connection active. |
| incoming_messages | Thread-safe queue containing received messages and local events. |

The receive_messages() method is automatically executed
by the background receiving thread.

The GUI should not call receive_messages() directly
or create another thread that reads from the client socket.

---

## 4. Connecting to the Server

Example for local testing:

```python
client.connect("127.0.0.1", 5000, "Player1")
```

Example for LAN multiplayer:

```python
client.connect("192.168.1.10", 5000, "Player1")
```

Replace the example LAN IP address with the actual
IPv4 address of the computer hosting the server.

Default configuration:

- Server bind address: 0.0.0.0
- Default game port: 5000
- Local testing address: 127.0.0.1
- Mock server port: 5001

The client automatically sends:

```json
{
    "type": "JOIN",
    "username": "Player1"
}
```

A successful TCP connection does not automatically
mean that the player has been accepted into the lobby.

The GUI must wait for the server's WELCOME response:

```json
{
    "type": "WELCOME",
    "player_id": "p1"
}
```

The player_id should be stored by the GUI for identifying
the local player.

If registration fails, the server should send an ERROR
message and close the connection.

---

## 5. Sending Messages

Use client.send() to transmit messages to the server.

Do not manually encode JSON or add newline delimiters.
The client and protocol modules handle these automatically.

### Starting the Game

```python
client.send({
    "type": "START_GAME"
})
```

Only the current host may successfully start the game,
subject to server validation.

### Sending a Chat Message

```python
client.send({
    "type": "CHAT",
    "message": "Hello Komsai!",
    "round": 1
})
```

### Performing a Night Action

```python
client.send({
    "type": "NIGHT_ACTION",
    "target": "p2",
    "round": 1
})
```

The server determines the action based on the player's role.

### Casting a Vote

```python
client.send({
    "type": "VOTE",
    "target": "p3",
    "round": 1
})
```

The target must be a player ID, not a username.

The round value must match the current round received
from the server.

These examples use fixed values for demonstration.
The GUI must use the actual selected target and current
round during gameplay.

All actions remain subject to server-side validation.

Refer to docs/protocol.md for the complete message formats.

---

## 6. Receiving Messages

The client automatically receives server messages through
a background thread.

Decoded messages are placed in:

```python
client.incoming_messages
```

For manual testing, a message can be retrieved using:

```python
message = client.incoming_messages.get(timeout=5)
print(message)
```

This blocking approach is suitable for terminal testing,
but should not be used directly in the Tkinter event loop.

The GUI should use non-blocking queue polling instead.

---

## 7. GUI Integration

The GUI developer should import and use GameClient
rather than implement separate socket communication.

### 7.1 Threading Architecture

The networking receiver runs in a background thread.

The Tkinter GUI runs on the main thread.

The incoming message queue acts as the communication
bridge between these two components.

The background networking thread must not directly
modify Tkinter widgets.

### 7.2 Polling Incoming Messages

Example integration pattern:

```python
import tkinter as tk
import queue

from client import GameClient

root = tk.Tk()
client = GameClient()

def handle_message(message):
    message_type = message["type"]

    # Replace these print statements with
    # the appropriate GUI updates.
    print(message_type, message)

def poll_messages():
    try:
        # Limit processing per cycle to keep
        # the GUI responsive.
        for _ in range(100):
            message = client.incoming_messages.get_nowait()
            handle_message(message)

    except queue.Empty:
        pass

    root.after(50, poll_messages)

root.after(50, poll_messages)
root.mainloop()
```

This example demonstrates queue polling only.
It is not a complete GUI implementation.

The GUI developer should adapt this pattern to the
actual application structure.

### 7.3 Message Handling Responsibilities

| Message Type | Suggested GUI Behavior |
|---|---|
| WELCOME | Store player ID and open the lobby. |
| PLAYER_LIST | Update player list and host controls. |
| ROLE | Display the player's private assigned role. |
| PHASE | Update the game screen, round, and timer. |
| PRIVATE_PROMPT | Display the appropriate private action panel. |
| ACTION_ACK | Confirm that an action or vote was accepted. |
| INVESTIGATION_RESULT | Display the private investigation result. |
| CHAT | Append the message to the chat display. |
| ELIMINATED | Update player status and available controls. |
| ANNOUNCEMENT | Display a public game announcement. |
| GAME_OVER | Display the winner and final role information. |
| ERROR | Display the server-generated error message. |
| LOCAL_ERROR | Display a local networking or protocol error. |
| LOCAL_DISCONNECTED | Update connection status and disable game controls. |

The GUI should follow the exact message fields defined
in docs/protocol.md.

### 7.4 Preventing GUI Freezing

The connect() method performs a synchronous connection
attempt and uses a five-second socket connection timeout.

The send() and disconnect() methods may also block.

Potentially blocking networking operations should be
executed outside the Tkinter main thread when necessary.

Any resulting widget updates must be scheduled or
processed on the main thread.

Disable duplicate connection attempts while a connection
operation is already in progress.

---

## 8. Server Integration Requirements

The server developer must follow the communication
contract defined in docs/protocol.md.

Networking requirements:

- Use IPv4 TCP sockets.
- Use UTF-8 JSON messages.
- Terminate each message with a newline delimiter.
- Use the shared protocol.py utilities.
- Maintain a separate message buffer for each connection.
- Handle fragmented and combined TCP messages.
- Synchronize concurrent writes to the same client socket.
- Associate player identities with their registered sockets.
- Validate incoming messages before processing actions.
- Handle disconnected clients and release their resources.

The server is authoritative over:

- Player registration
- Player IDs
- Host assignment
- Role assignment
- Game phases and rounds
- Night actions
- Voting
- Eliminations
- Win conditions
- Player disconnections

Private messages must only be sent to their intended
recipients.

The client does not independently enforce role secrecy.
The server must prevent private information from being
sent to unauthorized players.

---

## 9. Error Handling

### Server-Generated Errors

Example:

```json
{
    "type": "ERROR",
    "code": "INVALID_ACTION",
    "message": "Invalid action."
}
```

An ERROR message does not necessarily mean that
the connection has been terminated.

### Local Networking Events

The client may generate:

```json
{
    "type": "LOCAL_ERROR",
    "message": "Connection lost."
}
```

And:

```json
{
    "type": "LOCAL_DISCONNECTED"
}
```

These are local events placed in the incoming message
queue. They are not network messages and must not be
sent to the server.

A normal disconnection may produce only
LOCAL_DISCONNECTED.

Connection attempts and outgoing transmissions may
also raise exceptions that the GUI must handle.

Possible exceptions include:

- ValueError
- OSError
- ConnectionError
- ProtocolError

The GUI should handle these exceptions without
unexpectedly terminating the application.

---

## 10. Disconnecting

Use:

```python
client.disconnect()
```

The client attempts to notify the server using:

```json
{
    "type": "DISCONNECT"
}
```

It then closes the connection and performs socket cleanup.

The GUI should call disconnect() when the player leaves
the game or closes the application.

Do not rely on the DISCONNECT message always reaching
the server. The server must also detect socket closure
and unexpected network failures.

---

## 11. Testing Instructions

### 11.1 Automated Testing

Run from the project root directory:

```bash
python -m unittest tests.test_client -v
```

To run all available project tests:

```bash
python -m unittest discover -s tests -v
```

Verified results at the completion of independent
client development:

| Test Category | Passed |
|---|---|
| Client initialization | 3/3 |
| Client networking | 10/10 |
| Communication protocol | 8/8 |
| Total automated tests | 21/21 |

All 21 automated tests passed with no failures or errors.

The automated networking tests create temporary TCP
server sockets and do not require the actual game server
or manual mock server to be running.

### 11.2 Manual Mock Server Testing

Open two terminals in the project root directory.

Terminal 1:

```bash
python -m tests.mock_server
```

Terminal 2:

```bash
python
```

Inside the Python interactive shell:

```python
from client import GameClient

client = GameClient()

client.connect("127.0.0.1", 5001, "TestPlayer")

print(client.is_connected)

print(client.incoming_messages.get(timeout=5))
```

Expected response:

```python
{'type': 'WELCOME', 'player_id': 'p1'}
```

Test sending a message:

```python
client.send({
    "type": "CHAT",
    "message": "Hello Komsai!",
    "round": 1
})

print(client.incoming_messages.get(timeout=5))
```

Test server error handling:

```python
client.send({"type": "INVALID_TEST"})

print(client.incoming_messages.get(timeout=5))
```

Test disconnection:

```python
client.disconnect()

print(client.is_connected)

print(client.incoming_messages.get(timeout=5))
```

Expected final results:

```python
False
{'type': 'LOCAL_DISCONNECTED'}
```

Exit the Python interactive shell:

```python
exit()
```

The mock server handles one client session at a time.
Restart it before beginning another manual test session.

Verified manual tests:

- TCP connection and registration: PASSED
- Chat message transmission and reception: PASSED
- Server error response handling: PASSED
- Safe disconnection: PASSED

The mock server is intended only for independent
networking tests. It does not implement actual game rules.

---

## 12. Development and Integration Status

Completed:

- [x] Shared communication protocol
- [x] Client-side networking implementation
- [x] Background message receiving thread
- [x] Thread-safe incoming message queue
- [x] Connection and disconnection handling
- [x] Independent mock server
- [x] Manual networking tests
- [x] Automated client and protocol tests

Pending group integration:

- [ ] Integration with the actual game server
- [ ] Integration with the Tkinter GUI
- [ ] Multiplayer LAN testing
- [ ] Complete game phase testing
- [ ] Private role and action testing
- [ ] Unexpected disconnection during gameplay
- [ ] Final integration bug fixes
- [ ] Final project demonstration

---

## 13. Known Limitations

- Independent client tests do not verify complete
  multiplayer gameplay.
- The client does not implement server-side game logic.
- Automatic reconnection and mid-game rejoining are
  not supported by the current project design.
- TCP communication is not encrypted.
- Network operations may block and must be integrated
  carefully with the GUI.
- The current tests do not cover every possible
  concurrency or network failure scenario.

The implementation is ready for group integration,
subject to further testing with the actual server and GUI.

---

## 14. Development Coordination

Development branches:

- main: Shared integrated project
- feature/client: Client-side networking
- feature/server: Server and game logic
- feature/gui: Graphical user interface

Before changing shared message formats, method names,
role identifiers, or game phase identifiers, coordinate
with all group members.

Changes to the communication contract must be reflected
in docs/protocol.md and the affected implementations.

Use Pull Requests to review and integrate completed
features into the main branch.

---

## 15. References

- README.md
- docs/game_rules.md
- docs/protocol.md
- protocol.py
- client.py
- tests/test_client.py
- tests/test_protocol.py
- tests/mock_server.py
