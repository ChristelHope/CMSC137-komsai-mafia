
# HELL WEEK: Who Didn't Shower?
## Communication Protocol

Version: 1.0
Status: Initial development specification

This document defines the shared communication contract
between the server, client networking module, and GUI.

## 1. Network Configuration

| Configuration | Value |
| --- | --- |
| Address Family | IPv4 (AF_INET) |
| Socket Type | SOCK_STREAM |
| Transport Protocol | TCP |
| Default Port | 5000 |
| Server Bind Address | 0.0.0.0 |
| Local Testing Address | 127.0.0.1 |
| Receive Chunk Size | 4096 bytes |
| Encoding | UTF-8 |
| Message Format | JSON |
| Message Delimiter | Newline (\n) |
| Maximum Message Size | 65536 bytes, excluding delimiter |

## 2. Message Framing

TCP provides a continuous byte stream rather than
individual application messages.

Every JSON message must be encoded using UTF-8
and terminated with a newline character.

The receiver must buffer incoming bytes until
a complete newline-delimited message is available.

A single recv() operation may contain:

- A partial message.
- One complete message.
- Multiple complete messages.

Both the server and client must use the shared
utilities provided by protocol.py.

Outgoing messages are transmitted using sendall().

## 3. General Message Format

Every message must contain a string type field.

Example:

    {"type":"MESSAGE_TYPE","field":"value"}

The server identifies the sender through their
registered socket connection.

Clients must not be trusted to determine their
own roles, permissions, or game outcomes.

## 4. Standard Identifiers

### Player Roles

- UNSHOWERED
- SAFE_GUARD
- HYGIENE_INSPECTOR
- CIVILIAN

### Game Phases

- LOBBY
- NIGHT
- DISCUSSION
- VOTING
- GAME_OVER

### Night Actions

- INFECT
- PROTECT
- INVESTIGATE

### Winning Teams

- STUDENTS
- UNSHOWERED

### Elimination Reasons

- INFECTION
- VOTE
- DISCONNECT

Player IDs are strings assigned by the server,
such as p1, p2, and p3.

Round numbers begin at 1 when the game starts.
The lobby uses round 0.

## 5. Message Overview

| Message | Direction | Purpose |
| --- | --- | --- |
| JOIN | Client to Server | Register a player |
| WELCOME | Server to Client | Confirm registration |
| PLAYER_LIST | Server to All | Update public player information |
| START_GAME | Client to Server | Request game start |
| ROLE | Server to Client | Privately assign a role |
| PHASE | Server to All | Announce game phase |
| PRIVATE_PROMPT | Server to Client | Request private action |
| NIGHT_ACTION | Client to Server | Submit night action |
| CHAT | Bidirectional | Public discussion |
| VOTE | Client to Server | Submit a vote |
| ACTION_ACK | Server to Client | Confirm accepted action |
| INVESTIGATION_RESULT | Server to Inspector | Return private result |
| ELIMINATED | Server to All | Announce elimination |
| ANNOUNCEMENT | Server to All | Public game announcement |
| GAME_OVER | Server to All | Announce final results |
| ERROR | Server to Client | Report invalid request |
| DISCONNECT | Client to Server | Notify intentional disconnection |

## 6. Client-to-Server Messages

### 6.1 JOIN

Registers a player using their chosen username.

    {
      "type": "JOIN",
      "username": "Player1"
    }

This must be the first message sent after connecting.

### 6.2 START_GAME

Requests to begin the game.

    {
      "type": "START_GAME"
    }

Only the lobby host may send a valid start request.

### 6.3 CHAT

Submits a public discussion message.

    {
      "type": "CHAT",
      "message": "I suspect Player2.",
      "round": 1
    }

Only living players may send chat messages
during the DISCUSSION phase.

### 6.4 NIGHT_ACTION

Submits a private nighttime target.

    {
      "type": "NIGHT_ACTION",
      "target": "p2",
      "round": 1
    }

The server determines whether the action is
infection, protection, or investigation based
on the sender's assigned role.

The client does not specify its own role.

### 6.5 VOTE

Submits a vote against another living player.

    {
      "type": "VOTE",
      "target": "p2",
      "round": 1
    }

Only living players may vote during VOTING.

### 6.6 DISCONNECT

Notifies the server of intentional disconnection.

    {
      "type": "DISCONNECT"
    }

The server must also handle unexpected
socket disconnections.

## 7. Server-to-Client Messages

### 7.1 WELCOME

Confirms successful player registration.

    {
      "type": "WELCOME",
      "player_id": "p1"
    }

### 7.2 PLAYER_LIST

Updates public player information.

    {
      "type": "PLAYER_LIST",
      "host_id": "p1",
      "count": 2,
      "players": [
        {
          "id": "p1",
          "username": "Player1",
          "alive": true,
          "connected": true
        },
        {
          "id": "p2",
          "username": "Player2",
          "alive": true,
          "connected": true
        }
      ]
    }

Count represents currently connected registered players.

Secret roles must not be included in this message.

### 7.3 ROLE

Privately informs a player of their assigned role.

    {
      "type": "ROLE",
      "role": "SAFE_GUARD"
    }

This message must only be sent to the intended player.

### 7.4 PHASE

Announces the current game phase.

    {
      "type": "PHASE",
      "phase": "NIGHT",
      "round": 1,
      "duration": 30
    }

Duration is measured in seconds.

For untimed phases such as LOBBY and GAME_OVER,
duration is 0.

The server controls the actual phase deadline.
Client-side timers are for display purposes only.

### 7.5 PRIVATE_PROMPT

Requests an eligible special-role action.

    {
      "type": "PRIVATE_PROMPT",
      "action": "PROTECT",
      "targets": ["p1", "p2", "p3"],
      "round": 1
    }

Allowed actions:

- INFECT
- PROTECT
- INVESTIGATE

Targets contain eligible player IDs.

The GUI uses this message to display the
appropriate private nighttime interaction panel.

### 7.6 ACTION_ACK

Confirms that a night action or vote was accepted.

    {
      "type": "ACTION_ACK",
      "action": "NIGHT_ACTION",
      "round": 1
    }

Allowed action values:

- NIGHT_ACTION
- VOTE

The confirmation is sent only to the submitting player.

### 7.7 INVESTIGATION_RESULT

Privately returns an investigation result.

    {
      "type": "INVESTIGATION_RESULT",
      "target": "p2",
      "is_unshowered": false,
      "round": 1
    }

This message must only be sent to the
Hygiene Inspector.

It does not reveal other special roles.

### 7.8 CHAT

Broadcasts a validated public discussion message.

    {
      "type": "CHAT",
      "player_id": "p1",
      "username": "Player1",
      "message": "I suspect Player2.",
      "round": 1
    }

The server supplies the sender's identity.

### 7.9 ELIMINATED

Announces a player elimination.

    {
      "type": "ELIMINATED",
      "player_id": "p2",
      "reason": "INFECTION",
      "round": 1
    }

Allowed reasons:

- INFECTION
- VOTE
- DISCONNECT

The eliminated player's secret role is not revealed.

### 7.10 ANNOUNCEMENT

Broadcasts a public game announcement.

    {
      "type": "ANNOUNCEMENT",
      "message": "Everyone survived the night!"
    }

Announcements must not reveal confidential actions.

### 7.11 GAME_OVER

Announces the winning team and reveals all roles.

    {
      "type": "GAME_OVER",
      "winner": "STUDENTS",
      "players": [
        {
          "id": "p1",
          "username": "Player1",
          "role": "SAFE_GUARD",
          "alive": true
        },
        {
          "id": "p2",
          "username": "Player2",
          "role": "UNSHOWERED",
          "alive": false
        }
      ]
    }

The actual player list must contain all match
participants, including eliminated players.

### 7.12 ERROR

Notifies a client of an invalid request.

    {
      "type": "ERROR",
      "code": "INVALID_ACTION",
      "message": "You cannot perform this action."
    }

Suggested error codes:

- INVALID_MESSAGE
- INVALID_USERNAME
- USERNAME_TAKEN
- LOBBY_FULL
- GAME_ALREADY_STARTED
- NOT_HOST
- NOT_ENOUGH_PLAYERS
- INVALID_PHASE
- INVALID_ROUND
- INVALID_TARGET
- INVALID_ACTION
- DUPLICATE_ACTION
- NOT_REGISTERED

If registration fails, the server sends ERROR
and closes the unregistered connection.

## 8. Server Validation

The server must validate:

- Message type and required fields.
- Registered player identity.
- Current game phase and round.
- Assigned role and permissions.
- Living or eliminated status.
- Target eligibility.
- Host permissions.
- Duplicate actions and votes.
- Minimum and maximum player limits.

Invalid requests must not modify the game state.

## 9. Threading and Synchronization

### Server

- Handle multiple concurrent client connections.
- Protect shared game state using thread locks.
- Serialize writes to each individual client socket.
- Maintain a separate message buffer per connection.
- Control game phases and action deadlines.

### Client

- Maintain a TCP connection to the server.
- Receive messages using a background thread.
- Reconstruct complete messages using MessageBuffer.
- Serialize outgoing socket writes.
- Forward received messages to a thread-safe queue.

### GUI

- Access incoming messages through the client queue.
- Process queued messages using Tkinter after().
- Update widgets only from the main GUI thread.
- Send player actions through the GameClient interface.

## 10. Client Module Interface

The client.py module provides the GameClient class.

    GameClient()

    connect(host, port, username)
    send(message)
    disconnect()

Available attributes:

    is_connected
    incoming_messages

The incoming_messages attribute is a thread-safe queue.

Received server messages are forwarded as
Python dictionaries.

The GUI should not directly access the client socket.

The is_connected attribute indicates the status
of the TCP connection.

Successful player registration is confirmed
separately through the WELCOME message.

## 11. Local Client Events

The client module may generate local events to
notify the GUI about connection problems.

### LOCAL_DISCONNECTED

    {
      "type": "LOCAL_DISCONNECTED"
    }

### LOCAL_ERROR

    {
      "type": "LOCAL_ERROR",
      "message": "Connection lost."
    }

These events are generated locally and placed
in the incoming message queue.

They are not transmitted over the network.

## 12. Confidentiality

Private messages must only be transmitted
to their intended recipients.

The server must not broadcast:

- Secret role assignments.
- Private nighttime prompts.
- Infection target selections.
- Protection target selections.
- Investigation target selections.
- Investigation results.

Confidentiality is implemented through
server-controlled message routing.

Encryption is outside the initial project scope.

## 13. Protocol Changes

All members must agree on changes to message types,
field names, and accepted values.

This document must be updated whenever the
shared communication contract changes.

Maintaining a consistent protocol is necessary
for successful client-server-GUI integration.
