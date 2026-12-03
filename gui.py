
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: To be assigned (Member 3)
Module: Graphical User Interface

Responsible for displaying game screens, player
interactions, chat messages, private role panels,
voting, timers, and game results.

References:
- docs/game_rules.md
- docs/protocol.md
- client.py
"""

import tkinter as tk
from tkinter import ttk, messagebox
import queue

from client import GameClient
from protocol import DEFAULT_PORT, LOCAL_HOST


# ==================================================
# 1. GUI DEVELOPMENT TASKS
# ==================================================

# TODO 1: Create the main application window.

# TODO 2: Create the connection screen.
# Include server IP, port, username, and join button.

# TODO 3: Create the multiplayer lobby.
# Display connected players and host controls.

# TODO 4: Create the private role assignment screen.

# TODO 5: Create the nighttime game screen.

# TODO 6: Create private interaction panels.
# - Unshowered Student: select infection target.
# - Safe Guard: select protection target.
# - Hygiene Inspector: select investigation target.

# TODO 7: Display private investigation results.

# TODO 8: Create the public discussion and chat screen.

# TODO 9: Create the voting screen.

# TODO 10: Display phase information and countdown timers.

# TODO 11: Handle eliminated players and spectator mode.

# TODO 12: Create the game-over and results screen.

# TODO 13: Process incoming server messages.
# Use Tkinter after() to poll the client message queue.

# TODO 14: Handle connection errors and disconnections.

# TODO 15: Apply the game's visual theme and assets.


# ==================================================
# 2. CLIENT INTEGRATION NOTES
# ==================================================

# Create a GameClient instance to handle networking.

# Use client.connect(host, port, username)
# to establish a connection.

# Use client.send(message)
# to submit player actions.

# Use client.incoming_messages
# to retrieve incoming server messages.

# Use client.disconnect()
# when closing the application.

# Do not directly access the client's socket.

# Do not update Tkinter widgets from the
# client's background receiving thread.

# The server is authoritative for game state,
# player permissions, timers, and game outcomes.


# ==================================================
# 3. APPLICATION ENTRY POINT
# ==================================================

def main():
    """Launch the initial GUI window."""

    root = tk.Tk()
    root.title("HELL WEEK: Who Didn't Shower?")
    root.geometry("800x600")

    label = ttk.Label(
        root,
        text="HELL WEEK: Who Didn't Shower?",
        font=("Arial", 20, "bold")
    )
    label.pack(pady=30)

    status = ttk.Label(
        root,
        text="GUI implementation is pending."
    )
    status.pack(pady=10)

    root.mainloop()


if __name__ == "__main__":
    main()
