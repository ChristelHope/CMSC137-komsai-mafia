
# HELL WEEK: Who Didn't Shower?

A Komsai-themed Multiplayer Social Deduction Game

**CMSC 137 - Data Communication and Networking**  
Laboratory Exercise 6: Socket Programming

## Project Overview

HELL WEEK: Who Didn't Shower? is a satirical computer
science-themed adaptation of the classic social deduction
game, Mafia.

Players must communicate, investigate suspicious behavior,
and vote to identify the Unshowered Student while surviving
the challenges of hell week.

The game utilizes TCP socket programming, multithreading,
JSON message transmission, and a Tkinter graphical interface.

## Project Status

Currently under development.

## Game Specifications

- Minimum players: 5
- Maximum players: 10
- Network: Local Area Network (LAN)
- Architecture: Centralized client-server
- Protocol: TCP
- Message format: Newline-delimited JSON

## Player Roles

| Role | Count | Ability |
| --- | --- | --- |
| Unshowered Student (Mafia) | 1 | Infects a player |
| Safe Guard (Doctor) | 1 | Protects a player |
| Hygiene Inspector (Detective) | 1 | Investigates a player |
| Regular Komsai Student (Civilian) | 2-7 | Discusses and votes |

## Core Features

- Multiplayer TCP connections
- Player registration and waiting lobby
- Confidential random role assignment
- Public daytime discussions
- Private nighttime actions
- Infection, protection, and investigation
- Voting and player elimination
- Server-controlled game phases and timers
- Winning condition detection
- Connection and error handling
- Tkinter graphical user interface

## Technologies

- Python 3
- Socket
- Threading
- JSON
- Queue
- Tkinter
- Git and GitHub

No third-party Python packages are currently required.

## Project Structure

    CMSC137-komsai-mafia/
    |-- client.py
    |-- server.py
    |-- protocol.py
    |-- game_logic.py
    |-- gui.py
    |-- docs/
    |   |-- protocol.md
    |   |-- game_rules.md
    |-- tests/
    |-- assets/
    |-- .gitignore
    |-- README.md

## Work Distribution

| Member | Responsibilities |
| --- | --- |
| Chong | Repository setup, shared protocol, client networking |
| Member 2 | Server networking and game logic |
| Member 3 | GUI development and interface integration |

Each member is responsible for testing and documenting
their assigned components.

## Development Branches

- main - Stable shared version
- feature/client - Client networking
- feature/server - Server and game logic
- feature/gui - Graphical user interface

## Development Setup

Requirements:

- Python 3.11 or newer
- Tkinter
- Git
- Visual Studio Code (recommended)

Verify Python installation:

    python --version

Verify Tkinter installation:

    python -m tkinter

## Running the Game

Once the implementation is complete, start the server:

    python server.py

Then start the graphical client:

    python gui.py

Default port: 5000

Local testing address: 127.0.0.1

For LAN testing, use the server computer's local IPv4 address.

## Scope and Limitations

The initial implementation prioritizes one Unshowered
Student per game.

Multiple killers, private Mafia group chats, and
collaborative target selection are reserved for future
development.

The initial version does not include databases, persistent
accounts, multiple game rooms, or automatic reconnection.

## Documentation

- [Communication Protocol](docs/protocol.md)
- [Game Rules](docs/game_rules.md)

## Group Members

- Ong, Christel Hope (Chong)
- Tambolero, Marinelle Joan (Nelle)
- Yap, Mae Maricar (MM)

Developed for academic purposes.
