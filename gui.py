
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Mae Maricar R. Yap
Module: Graphical User Interface

Responsible for displaying game screens, player
interactions, chat messages, private role panels,
voting, timers, and game results.

References:
- docs/game_rules.md
- docs/protocol.md
- client.py
"""

import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

try:
    import pygame
except ImportError:
    pygame = None

from client import GameClient
from protocol import DEFAULT_PORT, LOCAL_HOST


# ==================================================
# 1. gui configuration
# ==================================================

WINDOW_TITLE = "HELL WEEK: Who Didn't Shower?"
WINDOW_SIZE = "900x650"
MINIMUM_PLAYERS = 5
MAXIMUM_PLAYERS = 10
CHAT_MAX_LENGTH = 300
ROLE_DISPLAY_NAMES = {"UNSHOWERED": "'Di Na Ligo"}


# ==================================================
# 2. main application
# ==================================================

class MafiaGUI:
    """Display the game and send player actions to the server."""

    def __init__(self, root):
        self.root = root
        self.root.title(WINDOW_TITLE)
        self.root.geometry(WINDOW_SIZE)
        self.root.minsize(760, 540)
        self.root.configure(bg="#171718")
        self.font_family = "Avenir Next"
        self.display_font_family = "Monaco"

        self.client = GameClient()

        self._audio_dir = Path(__file__).resolve().parent
        self._timer_audio_path = self._audio_dir / "timer.mp3"
        self._music_audio_path = self._audio_dir / "bg_music.mp3"
        self._audio_available = False
        self._timer_sound = None
        self._timer_audio_channel = None
        self._timer_audio_active = False
        self._timer_audio_after_id = None
        self._timer_warning_played = False
        if pygame is not None:
            try:
                pygame.mixer.init()
                self._audio_available = True
                if self._timer_audio_path.is_file():
                    self._timer_sound = pygame.mixer.Sound(
                        str(self._timer_audio_path)
                    )
                    self._timer_sound.set_volume(0.75)
            except pygame.error:
                pass

        # track state received from the server
        self.player_id = None
        self.username = ""
        self.players = []
        self.host_id = None
        self.role = None
        self.phase = "LOBBY"
        self._ensure_background_music()
        self.round_number = 0
        self.alive = True
        self.elimination_alert_shown = False
        self.pending_action = None
        self.action_targets = []
        self.action_submitted = False
        self.deadline = None
        self.winner = None
        self.results_players = []
        self.restart_ready_ids = set()
        self.restart_ready_count = 0
        self.restart_connected_count = 0
        self.restart_status_received = False

        self._build_styles()
        self._build_layout()
        self._show_connection_screen()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_server_messages)

    # ==================================================
    # 3. window and layout
    # ==================================================

    def _build_styles(self):
        style = ttk.Style()

        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # Dark charcoal surfaces with a vivid red accent for a game-night feel.
        self.colors = {
            "background": "#17181b",
            "surface": "#24252b",
            "input": "#303137",
            "ink": "#f1f1f3",
            "muted": "#a7a7b0",
            "accent": "#d74654",
            "accent_active": "#b93243",
            "selection": "#4b2932",
            "border": "#49373d",
            "danger": "#ff6975",
        }
        self.root.configure(bg=self.colors["background"])
        style.configure("TFrame", background=self.colors["background"])
        style.configure(
            "TLabel",
            background=self.colors["background"],
            foreground=self.colors["ink"],
            font=(self.font_family, 10),
        )
        style.configure(
            "TButton",
            font=(self.font_family, 10, "bold"),
            padding=(10, 7),
            background=self.colors["surface"],
            foreground=self.colors["ink"],
            bordercolor=self.colors["border"],
        )
        style.map(
            "TButton",
            background=[("active", self.colors["selection"]), ("disabled", self.colors["background"])],
            foreground=[("disabled", self.colors["muted"])],
        )
        style.configure(
            "TEntry",
            padding=(10, 8),
            fieldbackground=self.colors["input"],
            foreground=self.colors["ink"],
            bordercolor=self.colors["border"],
            lightcolor=self.colors["border"],
            darkcolor=self.colors["border"],
            insertcolor=self.colors["ink"],
        )
        style.configure(
            "TCombobox",
            padding=(10, 7),
            fieldbackground=self.colors["input"],
            foreground=self.colors["ink"],
            bordercolor=self.colors["border"],
            lightcolor=self.colors["border"],
            darkcolor=self.colors["border"],
            arrowcolor=self.colors["accent"],
        )
        style.map(
            "TEntry",
            bordercolor=[("focus", self.colors["accent"]), ("!focus", self.colors["border"])],
            lightcolor=[("focus", self.colors["accent"]), ("!focus", self.colors["border"])],
            darkcolor=[("focus", self.colors["accent"]), ("!focus", self.colors["border"])],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", self.colors["input"])],
            selectbackground=[("readonly", self.colors["selection"])],
            selectforeground=[("readonly", self.colors["ink"])],
        )
        style.configure(
            "Title.TLabel",
            font=(self.font_family, 31, "bold"),
            background=self.colors["background"],
            foreground=self.colors["accent"],
            anchor="center",
        )
        style.configure(
            "Eyebrow.TLabel",
            font=(self.display_font_family, 10, "bold"),
            background=self.colors["background"],
            foreground=self.colors["accent"],
            anchor="center",
        )
        style.configure(
            "Subtitle.TLabel",
            font=(self.font_family, 12),
            background=self.colors["background"],
            foreground=self.colors["muted"],
            anchor="center",
        )
        style.configure(
            "Card.TFrame",
            background=self.colors["surface"],
            relief="solid",
            borderwidth=1,
            bordercolor=self.colors["border"],
            lightcolor=self.colors["border"],
            darkcolor=self.colors["border"],
        )
        style.configure(
            "ConnectionCard.TFrame",
            background=self.colors["surface"],
            relief="flat",
            borderwidth=0,
        )
        style.configure("Accent.TFrame", background=self.colors["accent"])
        style.configure(
            "Card.TLabel",
            background=self.colors["surface"],
            foreground=self.colors["ink"],
            font=(self.font_family, 10),
        )
        style.configure(
            "CardHeading.TLabel",
            background=self.colors["surface"],
            foreground=self.colors["ink"],
            font=(self.display_font_family, 12, "bold"),
        )
        style.configure(
            "Timer.TLabel",
            background=self.colors["background"],
            foreground=self.colors["muted"],
            font=(self.font_family, 10, "bold"),
        )
        style.configure(
            "TimerDanger.TLabel",
            background=self.colors["background"],
            foreground=self.colors["danger"],
            font=(self.font_family, 10, "bold"),
        )
        style.configure(
            "Danger.TLabel",
            background=self.colors["surface"],
            foreground=self.colors["danger"],
            font=(self.font_family, 11, "bold"),
        )
        style.configure(
            "Primary.TButton",
            font=(self.display_font_family, 10, "bold"),
            padding=(14, 10),
            background=self.colors["accent"],
            foreground=self.colors["ink"],
            bordercolor=self.colors["accent"],
            lightcolor=self.colors["accent"],
            darkcolor=self.colors["accent"],
            relief="flat",
            borderwidth=0,
        )
        style.map(
            "Primary.TButton",
            background=[("active", self.colors["accent_active"]), ("disabled", self.colors["border"])],
            foreground=[("disabled", self.colors["muted"])],
        )

    def _build_layout(self):
        self.container = ttk.Frame(self.root, padding=24)
        self.container.pack(fill="both", expand=True)

        header = ttk.Frame(self.container)
        header.pack(fill="x", pady=(0, 10))

        ttk.Label(
            header,
            text="HELL WEEK",
            style="Title.TLabel",
            justify="center",
        ).pack(fill="x")

        ttk.Label(
            header,
            text="Who Didn't Shower?",
            style="Subtitle.TLabel",
            justify="center",
        ).pack(fill="x")

        self.content = ttk.Frame(self.container)
        self.content.pack(fill="both", expand=True)

        self.status_var = tk.StringVar()
        ttk.Label(
            self.container,
            textvariable=self.status_var,
            wraplength=850,
        ).pack(fill="x", pady=(12, 0))

    def _clear_content(self):
        for widget in self.content.winfo_children():
            widget.destroy()

    def _create_card(self, parent, title):
        card = ttk.Frame(parent, padding=18, style="Card.TFrame")
        ttk.Label(
            card,
            text=title,
            style="CardHeading.TLabel",
        ).pack(anchor="w", pady=(0, 10))
        return card

    def _create_rounded_card(self, parent, title):
        radius = 24
        shell = tk.Canvas(
            parent,
            bg=self.colors["background"],
            highlightthickness=0,
            borderwidth=0,
        )
        card = ttk.Frame(
            shell,
            padding=24,
            style="ConnectionCard.TFrame",
        )
        window_id = shell.create_window(radius, radius, window=card, anchor="nw")

        def redraw(event):
            width = max(event.width, 1)
            height = max(event.height, 1)
            corner = min(radius, width // 2, height // 2)
            points = (
                corner, 0, width - corner, 0, width, 0,
                width, corner, width, height - corner, width, height,
                width - corner, height, corner, height, 0, height,
                0, height - corner, 0, corner, 0, 0,
            )
            shell.delete("rounded-card")
            shell.create_polygon(
                points,
                smooth=True,
                splinesteps=20,
                fill=self.colors["surface"],
                outline=self.colors["border"],
                width=1,
                tags="rounded-card",
            )
            shell.tag_lower("rounded-card")
            shell.coords(window_id, corner, corner)
            shell.itemconfigure(window_id, width=max(width - 2 * corner, 1))

        shell.bind("<Configure>", redraw)
        ttk.Label(
            card,
            text=title,
            style="CardHeading.TLabel",
        ).pack(anchor="w", pady=(0, 12))
        ttk.Frame(card, height=3, style="Accent.TFrame").pack(fill="x", pady=(0, 8))
        return shell, card, radius

    # ==================================================
    # 4. connection screen
    # ==================================================

    def _show_connection_screen(self):
        self._clear_content()

        card_shell, card, corner_radius = self._create_rounded_card(
            self.content,
            "Join a game",
        )
        card_shell.pack(anchor="n", fill="x", padx=40, pady=(8, 34))

        self.host_var = tk.StringVar(value=LOCAL_HOST)
        self.port_var = tk.StringVar(value=str(DEFAULT_PORT))
        self.username_var = tk.StringVar()

        fields = [
            ("Server IP address", self.host_var),
            ("Port", self.port_var),
            ("Your username", self.username_var),
        ]

        for label, variable in fields:
            ttk.Label(
                card,
                text=label,
                style="Card.TLabel",
            ).pack(anchor="w", pady=(12, 5))

            entry = ttk.Entry(card, textvariable=variable)
            entry.pack(fill="x", pady=(0, 8))

            if label == "Your username":
                entry.focus_set()

        self.join_button = ttk.Button(
            card,
            text="Join Lobby",
            style="Primary.TButton",
            padding=(18, 13),
            command=self._connect,
        )
        self.join_button.pack(fill="x", pady=(18, 0))

        card.update_idletasks()
        card_shell.configure(height=card.winfo_reqheight() + 2 * corner_radius)

        self.root.bind("<Return>", lambda _event: self._connect())
        self.status_var.set("Enter the server address and a username to join.")

    def _connect(self):
        if self.client.is_connected:
            return

        host = self.host_var.get().strip()
        username = self.username_var.get().strip()

        try:
            port = int(self.port_var.get().strip())
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            messagebox.showerror(
                "Invalid port",
                "Enter a port number from 1 to 65535.",
            )
            return

        if not host:
            messagebox.showerror(
                "Missing server address",
                "Enter the server IP address.",
            )
            return

        if not username:
            messagebox.showerror(
                "Missing username",
                "Enter a username.",
            )
            return

        self.username = username
        self.join_button.configure(state="disabled")
        self.status_var.set("Connecting to the server…")

        # connect in the background so the window stays responsive
        threading.Thread(
            target=self._connect_in_background,
            args=(host, port, username),
            daemon=True,
        ).start()

    def _connect_in_background(self, host, port, username):
        try:
            self.client.connect(host, port, username)
        except Exception as error:
            self.root.after(
                0,
                lambda message=str(error): self._connection_failed(message),
            )

    def _connection_failed(self, message):
        if not self.root.winfo_exists():
            return

        self.join_button.configure(state="normal")
        self.status_var.set("Could not connect to the server.")
        messagebox.showerror("Connection failed", message)

    # ==================================================
    # 5. lobby screen
    # ==================================================

    def _show_lobby(self):
        self._clear_content()

        top = ttk.Frame(self.content)
        top.pack(fill="x")

        ttk.Label(
            top,
            text="Waiting Lobby",
            style="CardHeading.TLabel",
        ).pack(side="left")

        self.lobby_count_var = tk.StringVar()
        ttk.Label(
            top,
            textvariable=self.lobby_count_var,
        ).pack(side="right")

        columns = ttk.Frame(self.content)
        columns.pack(fill="both", expand=True, pady=(14, 0))

        players_card = self._create_card(columns, "Players")
        players_card.pack(side="left", fill="both", expand=True, padx=(0, 8))

        self.player_listbox = tk.Listbox(
            players_card,
            height=12,
            font=(self.font_family, 11),
            borderwidth=0,
            highlightthickness=0,
            bg=self.colors["input"],
            fg=self.colors["ink"],
            selectbackground=self.colors["selection"],
            selectforeground=self.colors["ink"],
        )
        self.player_listbox.pack(fill="both", expand=True)

        info_card = self._create_card(columns, "How to play")
        info_card.pack(side="left", fill="both", expand=True, padx=(8, 0))

        ttk.Label(
            info_card,
            text=(
                f"At least {MINIMUM_PLAYERS} players are needed. "
                "The host can start once enough players have joined.\n\n"
                "Keep your assigned role private. Special roles receive "
                "a private prompt when it is time to act."
            ),
            wraplength=300,
            justify="left",
            style="Card.TLabel",
        ).pack(anchor="nw")

        self.start_button = ttk.Button(
            info_card,
            text="Start Game",
            style="Primary.TButton",
            command=self._start_game,
        )
        self.start_button.pack(anchor="e", pady=(18, 0))

        self._refresh_player_list()
        self._update_host_controls()

    def _refresh_player_list(self):
        if not hasattr(self, "player_listbox"):
            return

        self.player_listbox.delete(0, tk.END)

        for player in self.players:
            name = player.get("username", "Unknown")
            details = []

            if player.get("id") == self.host_id:
                details.append("Host")
            if not player.get("connected", True):
                details.append("Disconnected")
            elif not player.get("alive", True):
                details.append("Eliminated")

            suffix = f" ({', '.join(details)})" if details else ""
            self.player_listbox.insert(tk.END, name + suffix)

        count = sum(
            1 for player in self.players
            if player.get("connected", True)
        )
        self.lobby_count_var.set(f"{count} / {MAXIMUM_PLAYERS} players")

    def _update_host_controls(self):
        if not hasattr(self, "start_button"):
            return

        am_host = self.player_id is not None and self.player_id == self.host_id
        connected_count = sum(
            1 for player in self.players
            if player.get("connected", True)
        )

        if am_host:
            enough_players = connected_count >= MINIMUM_PLAYERS
            self.start_button.configure(
                state="normal" if enough_players else "disabled",
                text=(
                    "Start Game" if enough_players
                    else f"Need {MINIMUM_PLAYERS - connected_count} more player(s)"
                ),
            )
        else:
            self.start_button.configure(
                text="Waiting for host",
                state="disabled",
            )

    def _start_game(self):
        self._send({"type": "START_GAME"})

    # ==================================================
    # 6. game screen and phase panels
    # ==================================================

    def _show_game_screen(self):
        self._clear_content()

        top = ttk.Frame(self.content)
        top.pack(fill="x", pady=(0, 12))

        self.phase_var = tk.StringVar()
        ttk.Label(
            top,
            textvariable=self.phase_var,
            style="CardHeading.TLabel",
        ).pack(side="left")

        self.timer_var = tk.StringVar()
        self.timer_label = ttk.Label(
            top,
            textvariable=self.timer_var,
            style="Timer.TLabel",
        )
        self.timer_label.pack(side="right")

        columns = ttk.Frame(self.content)
        columns.pack(fill="both", expand=True)

        self.game_panel = self._create_card(columns, "Game")
        self.game_panel.pack(side="left", fill="both", expand=True, padx=(0, 8))

        side = ttk.Frame(columns)
        side.pack(side="left", fill="both", expand=True, padx=(8, 0))

        players_card = self._create_card(side, "Players")
        players_card.pack(fill="both", expand=True)

        self.game_player_listbox = tk.Listbox(
            players_card,
            height=8,
            font=(self.font_family, 10),
            borderwidth=0,
            highlightthickness=0,
            bg=self.colors["surface"],
            fg=self.colors["ink"],
            selectbackground=self.colors["selection"],
            selectforeground=self.colors["ink"],
        )
        self.game_player_listbox.pack(fill="both", expand=True)

        chat_card = self._create_card(side, "Discussion")
        chat_card.pack(fill="both", expand=True, pady=(12, 0))

        self.chat_log = tk.Text(
            chat_card,
            height=9,
            wrap="word",
            state="disabled",
            font=(self.font_family, 10),
            bg=self.colors["input"],
            fg=self.colors["ink"],
            insertbackground=self.colors["ink"],
            borderwidth=0,
        )
        self.chat_log.tag_configure(
            "announcement",
            foreground=self.colors["muted"],
            background=self.colors["input"],
            font=(self.display_font_family, 9, "bold"),
            justify="center",
            lmargin1=8,
            lmargin2=8,
            rmargin=8,
            spacing1=6,
            spacing3=6,
        )
        self.chat_log.tag_configure(
            "private_notice",
            foreground="#f0c879",
            background="#3b3328",
            font=(self.display_font_family, 9, "bold"),
            justify="center",
            lmargin1=8,
            lmargin2=8,
            rmargin=8,
            spacing1=6,
            spacing3=6,
        )
        self.chat_log.tag_configure(
            "eliminated_notice",
            foreground=self.colors["danger"],
            background="#48242b",
            font=(self.display_font_family, 10, "bold"),
            justify="center",
            lmargin1=8,
            lmargin2=8,
            rmargin=8,
            spacing1=6,
            spacing3=6,
        )
        self._chat_sender_styles = {}
        self.chat_log.pack(fill="both", expand=True)

        chat_controls = ttk.Frame(chat_card)
        chat_controls.pack(fill="x", pady=(8, 0))

        self.chat_var = tk.StringVar()
        self.chat_entry = ttk.Entry(chat_controls, textvariable=self.chat_var)
        self.chat_entry.pack(side="left", fill="x", expand=True)
        self.chat_entry.bind("<Return>", lambda _event: self._send_chat())

        self.chat_button = ttk.Button(
            chat_controls,
            text="Send",
            command=self._send_chat,
        )
        self.chat_button.pack(side="left", padx=(6, 0))

        self._refresh_game_players()
        self._render_phase_panel()

    def _render_phase_panel(self):
        if not hasattr(self, "game_panel"):
            return

        # remove the controls from the previous phase
        children = self.game_panel.winfo_children()
        for widget in children[1:]:
            widget.destroy()

        if self.phase_var.get() == "":
            self.phase_var.set(
                f"Round {self.round_number} — {self.phase.title()}"
            )

        if self.role:
            role_name = ROLE_DISPLAY_NAMES.get(
                self.role, self.role.replace("_", " ").title()
            )
            ttk.Label(
                self.game_panel,
                text=f"Your role: {role_name}",
                style="Card.TLabel",
                font=(self.display_font_family, 12, "bold"),
            ).pack(anchor="w", pady=(0, 12))

        if not self.alive:
            if self.phase == "GAME_OVER":
                self._render_results_panel()
                self._update_chat_controls()
                return
            ttk.Label(
                self.game_panel,
                text=(
                    "You have been eliminated. You can watch the game, "
                    "but you cannot act or chat."
                ),
                wraplength=340,
                style="Danger.TLabel",
            ).pack(anchor="w")
            self._update_chat_controls()
            return

        if self.phase == "NIGHT":
            self._render_night_panel()
        elif self.phase == "DISCUSSION":
            ttk.Label(
                self.game_panel,
                text="Discuss who you think is 'Di Na Ligo.",
                wraplength=340,
                style="Card.TLabel",
            ).pack(anchor="w")
        elif self.phase == "VOTING":
            self._render_vote_panel()
        elif self.phase == "GAME_OVER":
            self._render_results_panel()

        self._update_chat_controls()

    def _render_night_panel(self):
        action_instructions = {
            "INFECT": "Choose someone to infect.",
            "PROTECT": "Choose someone to protect.",
            "INVESTIGATE": "Choose someone to investigate.",
        }

        if not self.pending_action:
            ttk.Label(
                self.game_panel,
                text=(
                    "It is night. Wait for your private action prompt "
                    "or for the server to finish the other players' actions."
                ),
                wraplength=340,
                style="Card.TLabel",
            ).pack(anchor="w")
            return

        ttk.Label(
            self.game_panel,
            text=action_instructions.get(
                self.pending_action,
                "Choose a target.",
            ),
            wraplength=340,
            style="Card.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        choices = self._target_players(self.action_targets)
        if not choices:
            ttk.Label(
                self.game_panel,
                text="There are no valid targets available.",
                style="Card.TLabel",
            ).pack(anchor="w")
            return

        self.target_var = tk.StringVar()
        labels = [f"{p['username']} ({p['id']})" for p in choices]
        self.target_by_label = {
            f"{p['username']} ({p['id']})": p["id"]
            for p in choices
        }

        self.target_combo = ttk.Combobox(
            self.game_panel,
            textvariable=self.target_var,
            state="readonly",
            values=labels,
        )
        self.target_combo.pack(fill="x", pady=(0, 10))

        self.action_button = ttk.Button(
            self.game_panel,
            text="Submit Action",
            style="Primary.TButton",
            command=self._submit_night_action,
            state="disabled" if self.action_submitted else "normal",
        )
        self.action_button.pack(anchor="e")

    def _submit_night_action(self):
        target_id = self.target_by_label.get(self.target_var.get())

        if not target_id:
            messagebox.showinfo("Choose a target", "Select a player first.")
            return

        self._send({
            "type": "NIGHT_ACTION",
            "target": target_id,
            "round": self.round_number,
        })

    def _render_vote_panel(self):
        ttk.Label(
            self.game_panel,
            text="Vote for a living player. You cannot vote for yourself.",
            wraplength=340,
            style="Card.TLabel",
        ).pack(anchor="w", pady=(0, 10))

        choices = [
            player for player in self._target_players()
            if player.get("id") != self.player_id
        ]

        if not choices:
            ttk.Label(
                self.game_panel,
                text="There are no valid players to vote for.",
                style="Card.TLabel",
            ).pack(anchor="w")
            return

        self.target_var = tk.StringVar()
        labels = [f"{p['username']} ({p['id']})" for p in choices]
        self.target_by_label = {
            f"{p['username']} ({p['id']})": p["id"]
            for p in choices
        }

        self.target_combo = ttk.Combobox(
            self.game_panel,
            textvariable=self.target_var,
            state="readonly",
            values=labels,
        )
        self.target_combo.pack(fill="x", pady=(0, 10))

        self.vote_button = ttk.Button(
            self.game_panel,
            text="Cast Vote",
            style="Primary.TButton",
            command=self._submit_vote,
            state="disabled" if self.action_submitted else "normal",
        )
        self.vote_button.pack(anchor="e")

    def _submit_vote(self):
        target_id = self.target_by_label.get(self.target_var.get())

        if not target_id:
            messagebox.showinfo("Choose a player", "Select someone to vote for.")
            return

        self._send({
            "type": "VOTE",
            "target": target_id,
            "round": self.round_number,
        })

    def _render_results_panel(self):
        title = "Game Over"
        if self.winner:
            title += f" — {self.winner.title()} win"

        ttk.Label(
            self.game_panel,
            text=title,
            style="Card.TLabel",
            font=(self.display_font_family, 13, "bold"),
        ).pack(anchor="w", pady=(0, 10))

        for player in self.results_players:
            player_role = player.get("role", "Unknown")
            role = ROLE_DISPLAY_NAMES.get(
                player_role, player_role.replace("_", " ").title()
            )
            state = "alive" if player.get("alive") else "eliminated"
            ttk.Label(
                self.game_panel,
                text=f"{player.get('username', 'Unknown')} — {role} ({state})",
                style="Card.TLabel",
            ).pack(anchor="w")

        if not self.results_players:
            ttk.Label(
                self.game_panel,
                text="The server did not provide final player results.",
                wraplength=340,
                style="Card.TLabel",
            ).pack(anchor="w")

        if self.player_id == self.host_id:
            self.restart_button = ttk.Button(
                self.game_panel,
                text="Restart Game",
                style="Primary.TButton",
                command=self._restart_game,
            )
            self.restart_button.pack(fill="x", pady=(18, 0))
        else:
            controls = ttk.Frame(self.game_panel)
            controls.pack(fill="x", pady=(18, 0))
            self.play_again_button = ttk.Button(
                controls,
                text="Play Again",
                style="Primary.TButton",
                command=self._ready_for_restart,
            )
            self.play_again_button.pack(side="left", fill="x", expand=True)
            self.quit_button = ttk.Button(
                controls,
                text="Quit",
                command=self._on_close,
            )
            self.quit_button.pack(side="left", padx=(8, 0))
        self._refresh_restart_controls()

    def _refresh_restart_controls(self):
        connected_count = (
            self.restart_connected_count
            if self.restart_status_received
            else sum(1 for player in self.players if player.get("connected", True))
        )
        am_host = self.player_id is not None and self.player_id == self.host_id

        if am_host and hasattr(self, "restart_button"):
            ready_count = self.restart_ready_count if self.restart_status_received else 1
            if connected_count < MINIMUM_PLAYERS:
                text = f"Need {MINIMUM_PLAYERS - connected_count} more players"
                state = "disabled"
            elif ready_count < connected_count:
                text = f"Waiting for players ({ready_count}/{connected_count} ready)"
                state = "disabled"
            else:
                text = "Restart Game"
                state = "normal"
            self.restart_button.configure(text=text, state=state)

        if not am_host and hasattr(self, "play_again_button"):
            ready = self.player_id in self.restart_ready_ids
            self.play_again_button.configure(
                text="Ready — waiting for host" if ready else "Play Again",
                state="disabled" if ready else "normal",
            )

    def _ready_for_restart(self):
        self._send({"type": "READY_FOR_RESTART"})
        self.status_var.set("Your choice was sent to the host.")

    def _restart_game(self):
        self._send({"type": "RESTART_GAME"})

    # ==================================================
    # 7. server message handling
    # ==================================================

    def _poll_server_messages(self):
        try:
            while True:
                message = self.client.incoming_messages.get_nowait()
                self._handle_server_message(message)
        except queue.Empty:
            pass

        self._update_timer()
        self._ensure_background_music()
        self.root.after(100, self._poll_server_messages)

    def _handle_server_message(self, message):
        message_type = message.get("type")

        if message_type == "WELCOME":
            self.player_id = message.get("player_id")
            self._show_lobby()
            self.status_var.set(f"Connected as {self.username}.")

        elif message_type == "PLAYER_LIST":
            previous_host_id = self.host_id
            self.players = message.get("players", [])
            self.host_id = message.get("host_id")

            if self.phase == "LOBBY":
                self._refresh_player_list()
                self._update_host_controls()
            elif hasattr(self, "game_player_listbox"):
                self._refresh_game_players()
                if self.phase == "GAME_OVER":
                    if self.host_id != previous_host_id:
                        self._render_phase_panel()
                    else:
                        self._refresh_restart_controls()

        elif message_type == "ROLE":
            self.role = message.get("role")
            self.alive = True
            self.elimination_alert_shown = False
            self.pending_action = None
            self.action_submitted = False
            self.status_var.set("Your private role has been assigned.")
            if self.phase != "GAME_OVER":
                self._render_phase_panel()

        elif message_type == "PHASE":
            self.phase = message.get("phase", self.phase)
            self.round_number = message.get("round", self.round_number)
            self._timer_warning_played = False

            self._ensure_background_music()

            duration = message.get("duration")
            self.deadline = (
                time.monotonic() + duration
                if isinstance(duration, (int, float))
                else None
            )

            self.action_submitted = False
            self.pending_action = None

            if self.phase != "LOBBY":
                if not hasattr(self, "game_panel"):
                    self._show_game_screen()
                self.phase_var.set(
                    f"Round {self.round_number} — {self.phase.title()}"
                )
                self._render_phase_panel()

            self.status_var.set(
                f"Round {self.round_number} — {self.phase.title()} phase."
            )

        elif message_type == "PRIVATE_PROMPT":
            self.pending_action = message.get("action")
            self.action_targets = message.get("targets", [])
            self.round_number = message.get("round", self.round_number)
            self.action_submitted = False
            self._render_phase_panel()

        elif message_type == "INVESTIGATION_RESULT":
            target_id = message.get("target")
            target = next(
                (p for p in self.players if p.get("id") == target_id),
                None,
            )
            target_name = target.get("username", target_id) if target else target_id

            if message.get("is_unshowered"):
                result = "is 'Di Na Ligo"
            else:
                result = "is not 'Di Na Ligo"

            self._append_chat(f"{target_name} {result}.", kind="private")

        elif message_type == "ACTION_ACK":
            self.action_submitted = True
            self._render_phase_panel()
            self.status_var.set("The server accepted your action.")

        elif message_type == "CHAT":
            self._append_chat(
                message.get("message", ""),
                kind="chat",
                sender=message.get("username", "Player"),
            )

        elif message_type == "ANNOUNCEMENT":
            self._append_chat(message.get("message", ""), kind="notice")

        elif message_type == "RESTART_STATUS":
            self.restart_ready_ids = set(message.get("ready_player_ids", []))
            self.restart_ready_count = message.get("ready_count", 0)
            self.restart_connected_count = message.get("connected_count", 0)
            self.restart_status_received = True
            self._refresh_restart_controls()

        elif message_type == "ELIMINATED":
            if message.get("player_id") == self.player_id:
                self.alive = False
                self.pending_action = None
                self.status_var.set("You have been eliminated.")
                if not self.elimination_alert_shown:
                    self.elimination_alert_shown = True
                    try:
                        self.root.bell()
                    except tk.TclError:
                        pass
                self._append_chat("You have been eliminated.", kind="eliminated")
                self._render_phase_panel()
            else:
                player = next(
                    (p for p in self.players if p.get("id") == message.get("player_id")),
                    None,
                )
                name = player.get("username", "A player") if player else "A player"
                self._append_chat(f"{name} has been eliminated.", kind="notice")

        elif message_type == "GAME_OVER":
            self.phase = "GAME_OVER"
            self.winner = message.get("winner")
            self.results_players = message.get("players", [])
            self.restart_ready_ids.clear()
            self.restart_ready_count = 1 if self.player_id == self.host_id else 0
            self.restart_connected_count = sum(
                1 for player in self.players if player.get("connected", True)
            )
            self.restart_status_received = False
            self._render_phase_panel()
            self.status_var.set("The game has ended.")

        elif message_type == "ERROR":
            self.action_submitted = False
            self._render_phase_panel()
            self.status_var.set(message.get("message", "The server reported an error."))

        elif message_type == "LOCAL_ERROR":
            self.status_var.set(message.get("message", "Connection error."))

        elif message_type == "LOCAL_DISCONNECTED":
            self._stop_all_audio()
            self.status_var.set("Disconnected from the server.")
            
            # join was rejected: allow another try
            if self.player_id is None:
                self.join_button.configure(state="normal")
            messagebox.showinfo(
                "Disconnected",
                "The connection to the server has ended.",
            )

        if hasattr(self, "game_player_listbox"):
            self._refresh_game_players()
        self._update_chat_controls()

    # ==================================================
    # 8. player, chat, and timer helpers
    # ==================================================

    def _target_players(self, allowed_ids=None):
        allowed = set(allowed_ids) if allowed_ids is not None else None

        return [
            player for player in self.players
            if player.get("connected", True)
            and player.get("alive", True)
            and (allowed is None or player.get("id") in allowed)
        ]

    def _refresh_game_players(self):
        if not hasattr(self, "game_player_listbox"):
            return

        self.game_player_listbox.delete(0, tk.END)

        for player in self.players:
            name = player.get("username", "Unknown")
            details = []

            if player.get("id") == self.player_id:
                details.append("you")
            if not player.get("connected", True):
                details.append("disconnected")
            elif not player.get("alive", True):
                details.append("eliminated")

            suffix = f" ({', '.join(details)})" if details else ""
            self.game_player_listbox.insert(tk.END, name + suffix)

    def _append_chat(self, text, kind="notice", sender=None):
        if not hasattr(self, "chat_log"):
            self.status_var.set(text)
            return

        self.chat_log.configure(state="normal")
        if kind == "chat":
            bubble_palette = (
                ("#333842", "#9db8e8"),
                ("#303b37", "#97cbb0"),
                ("#3b3541", "#c2a5de"),
                ("#3e372d", "#dcc08f"),
            )
            speaker = sender or "Player"
            if speaker not in self._chat_sender_styles:
                if speaker == self.username:
                    background, name_color = self.colors["selection"], self.colors["danger"]
                else:
                    index = len(self._chat_sender_styles) % len(bubble_palette)
                    background, name_color = bubble_palette[index]
                bubble_tag = f"chat_bubble_{len(self._chat_sender_styles)}"
                sender_tag = f"chat_sender_{len(self._chat_sender_styles)}"
                self.chat_log.tag_configure(
                    bubble_tag,
                    background=background,
                    foreground=self.colors["ink"],
                    justify="right" if speaker == self.username else "left",
                    lmargin1=10,
                    lmargin2=10,
                    rmargin=10,
                    spacing1=4,
                    spacing3=4,
                )
                self.chat_log.tag_configure(
                    sender_tag,
                    foreground=name_color,
                    font=(self.display_font_family, 9, "bold"),
                )
                self._chat_sender_styles[speaker] = (bubble_tag, sender_tag)
            bubble_tag, sender_tag = self._chat_sender_styles[speaker]
            self.chat_log.insert(tk.END, f"{speaker}\n", (bubble_tag, sender_tag))
            self.chat_log.insert(tk.END, f"{text}\n\n", (bubble_tag,))
        else:
            tag = {
                "private": "private_notice",
                "eliminated": "eliminated_notice",
            }.get(kind, "announcement")
            prefix = "PRIVATE  •  " if kind == "private" else "◆  "
            self.chat_log.insert(tk.END, f"{prefix}{text}\n\n", (tag,))

        self.chat_log.see(tk.END)
        self.chat_log.configure(state="disabled")

    def _update_chat_controls(self):
        if not hasattr(self, "chat_entry"):
            return

        enabled = (
            self.phase == "DISCUSSION"
            and self.alive
            and self.client.is_connected
        )
        state = "normal" if enabled else "disabled"

        self.chat_entry.configure(state=state)
        self.chat_button.configure(state=state)

    def _send_chat(self):
        text = self.chat_var.get().strip()

        if not text:
            return

        if len(text) > CHAT_MAX_LENGTH:
            messagebox.showwarning(
                "Message too long",
                f"Chat messages must be {CHAT_MAX_LENGTH} characters or fewer.",
            )
            return

        self._send({
            "type": "CHAT",
            "message": text,
            "round": self.round_number,
        })
        self.chat_var.set("")

    def _send(self, message):
        try:
            self.client.send(message)
        except (ConnectionError, OSError, ValueError) as error:
            self.status_var.set(str(error))
            messagebox.showerror("Could not send", str(error))

    def _update_timer(self):
        if not hasattr(self, "timer_var"):
            return

        if self.deadline is None:
            self.timer_var.set("")
            self.timer_label.configure(style="Timer.TLabel")
            return

        remaining = max(0, int(self.deadline - time.monotonic() + 0.99))
        self.timer_var.set(f"Time remaining: {remaining}s")
        self.timer_label.configure(
            style="TimerDanger.TLabel" if remaining <= 10 else "Timer.TLabel"
        )

        if remaining <= 10 and not self._timer_warning_played:
            self._timer_warning_played = True
            self._play_timer_audio()

    def _play_timer_audio(self):
        self._stop_timer_audio()
        if not self._audio_available or self._timer_sound is None:
            return

        try:
            self._timer_audio_channel = self._timer_sound.play()
            self._timer_audio_active = True
            self._timer_audio_after_id = self.root.after(
                int(self._timer_sound.get_length() * 1000) + 250,
                self._finish_timer_audio,
            )
        except pygame.error:
            self._timer_audio_active = False

    def _stop_timer_audio(self):
        if self._timer_audio_after_id is not None:
            try:
                self.root.after_cancel(self._timer_audio_after_id)
            except tk.TclError:
                pass
            self._timer_audio_after_id = None

        if self._timer_audio_active and self._audio_available:
            if self._timer_audio_channel is not None:
                self._timer_audio_channel.stop()
                self._timer_audio_channel = None
            self._timer_audio_active = False

    def _finish_timer_audio(self):
        self._timer_audio_after_id = None
        if not self._timer_audio_active:
            return
        self._timer_audio_channel = None
        self._timer_audio_active = False

    def _ensure_background_music(self):
        if (
            not self._audio_available
            or not self._music_audio_path.is_file()
            or pygame.mixer.music.get_busy()
        ):
            return

        try:
            pygame.mixer.music.load(str(self._music_audio_path))
            pygame.mixer.music.set_volume(0.30)
            pygame.mixer.music.play(-1)
        except pygame.error:
            pass

    def _stop_background_music(self):
        if self._audio_available and not self._timer_audio_active:
            pygame.mixer.music.stop()

    def _stop_all_audio(self):
        if self._timer_audio_after_id is not None:
            try:
                self.root.after_cancel(self._timer_audio_after_id)
            except tk.TclError:
                pass
            self._timer_audio_after_id = None
        if self._audio_available:
            pygame.mixer.music.stop()
        if self._timer_audio_channel is not None:
            self._timer_audio_channel.stop()
            self._timer_audio_channel = None
        self._timer_audio_active = False

    # ==================================================
    # 9. shutdown and entry point
    # ==================================================

    def _on_close(self):
        self._stop_all_audio()
        try:
            self.client.disconnect()
        except Exception:
            pass

        self.root.destroy()


def main():
    """Launch the game interface."""

    root = tk.Tk()
    MafiaGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
