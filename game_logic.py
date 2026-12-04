"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: To be assigned (Member 2)
Module: Server-side Game Logic

Responsible for managing player roles, game phases,
night actions, voting, eliminations, and winning conditions.

References:
- docs/game_rules.md
- docs/protocol.md
"""

import random
from collections import Counter
from dataclasses import dataclass
from typing import Optional

from protocol import MIN_PLAYERS, MAX_PLAYERS


# ==================================================
# 1. PLAYER ROLES
# ==================================================

UNSHOWERED = "UNSHOWERED"
SAFE_GUARD = "SAFE_GUARD"
HYGIENE_INSPECTOR = "HYGIENE_INSPECTOR"
CIVILIAN = "CIVILIAN"


# ==================================================
# 2. GAME PHASES
# ==================================================

LOBBY = "LOBBY"
NIGHT = "NIGHT"
DISCUSSION = "DISCUSSION"
VOTING = "VOTING"
GAME_OVER = "GAME_OVER"


# ==================================================
# 3. DEFAULT PHASE DURATIONS (SECONDS)
# ==================================================

NIGHT_DURATION = 30
DISCUSSION_DURATION = 60
VOTING_DURATION = 30


# ==================================================
# 4. OTHER CONSTANTS
# ==================================================

# Winning teams
TEAM_STUDENTS = "STUDENTS"
TEAM_UNSHOWERED = "UNSHOWERED"

# Night actions (the action is decided by the player's role)
ACTION_INFECT = "INFECT"
ACTION_PROTECT = "PROTECT"
ACTION_INVESTIGATE = "INVESTIGATE"
ACTION_VOTE = "VOTE"

ROLE_ACTIONS = {
    UNSHOWERED: ACTION_INFECT,
    SAFE_GUARD: ACTION_PROTECT,
    HYGIENE_INSPECTOR: ACTION_INVESTIGATE,
}

ROLE_DESCRIPTIONS = {
    UNSHOWERED: (
        "You are the Unshowered Student. Secretly infect one student "
        "each night and avoid being voted out."
    ),
    SAFE_GUARD: (
        "You are the Safe Guard. Each night, protect one student "
        "(or yourself) from infection."
    ),
    HYGIENE_INSPECTOR: (
        "You are the Hygiene Inspector. Each night, investigate one "
        "student to learn whether they are the Unshowered Student."
    ),
    CIVILIAN: (
        "You are a Regular Komsai Student. Discuss, investigate, and "
        "vote out the Unshowered Student."
    ),
}

# Reasons for elimination (sent in ELIMINATED messages)
REASON_INFECTED = "INFECTED"
REASON_VOTED_OUT = "VOTED_OUT"
REASON_DISCONNECTED = "DISCONNECTED"

MAX_USERNAME_LENGTH = 20
MAX_CHAT_LENGTH = 300

# Event recipient meaning "every connected client"
BROADCAST = None


# ==================================================
# 5. ERRORS AND SMALL HELPERS
# ==================================================

class GameError(Exception):
    """
    A rejected request (invalid phase, bad target, duplicate action...).

    `code` is a short machine-readable string and `message` is text for
    the player. server.py turns it into an ERROR message.
    """

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _to_all(message):
    return (BROADCAST, message)


def _to_player(player_id, message):
    return (player_id, message)


def _announcement(text, **extra):
    message = {"type": "ANNOUNCEMENT", "message": text}
    message.update(extra)
    return message


# ==================================================
# 6. PLAYER STATE  (TODO 1)
# ==================================================

@dataclass
class Player:
    """One registered player."""

    player_id: int
    username: str
    role: Optional[str] = None
    alive: bool = True
    is_host: bool = False
    connected: bool = True
    elimination_reason: Optional[str] = None


# ==================================================
# 7. GAME STATE AND RULES
# ==================================================

class Game:
    """Complete state and rules of one game session."""

    def __init__(
        self,
        night_duration=NIGHT_DURATION,
        discussion_duration=DISCUSSION_DURATION,
        voting_duration=VOTING_DURATION,
        rng=None,
    ):
        self.durations = {
            NIGHT: night_duration,
            DISCUSSION: discussion_duration,
            VOTING: voting_duration,
        }
        self.rng = rng or random.Random()

        self.players = {}          # player_id -> Player (join order)
        self._next_player_id = 1

        self.phase = LOBBY
        self.round = 0
        # Increases on every phase change. server.py uses it to ignore
        # stale phase timers.
        self.phase_id = 0
        self.winner = None

        self.night_submissions = {}   # player_id -> target_id
        self._night_eligible = set()  # special roles alive at night start
        self.votes = {}               # voter_id -> target_id

    # --------------------------------------------------
    # Queries
    # --------------------------------------------------

    def phase_duration(self):
        """Duration in seconds of the current phase (0 = untimed)."""
        return self.durations.get(self.phase, 0)

    def living_players(self):
        return [p for p in self.players.values() if p.alive]

    def get_player(self, player_id):
        return self.players.get(player_id)

    def find_player(self, reference):
        """
        Find a player by id (int) or username (str).
        Booleans are rejected because bool is a subclass of int.
        """
        if isinstance(reference, bool):
            return None
        if isinstance(reference, int):
            return self.players.get(reference)
        if isinstance(reference, str):
            wanted = reference.strip().lower()
            for player in self.players.values():
                if player.username.lower() == wanted:
                    return player
        return None

    def _require_player(self, player_id):
        player = self.players.get(player_id)
        if player is None:
            raise GameError("UNKNOWN_PLAYER", "You are not registered.")
        return player

    # --------------------------------------------------
    # Message builders
    # --------------------------------------------------

    def _status(self, player):
        if self.phase == LOBBY:
            return "WAITING"
        if player.alive:
            return "ALIVE"
        if player.elimination_reason == REASON_DISCONNECTED:
            return "DISCONNECTED"
        return "ELIMINATED"

    def _player_list_message(self):
        host = next((p for p in self.players.values() if p.is_host), None)
        return {
            "type": "PLAYER_LIST",
            "phase": self.phase,
            "count": len(self.players),
            "min_players": MIN_PLAYERS,
            "max_players": MAX_PLAYERS,
            "host_id": host.player_id if host else None,
            "players": [
                {
                    "player_id": p.player_id,
                    "username": p.username,
                    "alive": p.alive,
                    "status": self._status(p),
                    "is_host": p.is_host,
                    "connected": p.connected,
                }
                for p in self.players.values()
            ],
        }

    def _phase_message(self):
        return {
            "type": "PHASE",
            "phase": self.phase,
            "round": self.round,
            "duration": self.phase_duration(),
        }

    def _set_phase(self, phase):
        self.phase = phase
        self.phase_id += 1

    # --------------------------------------------------
    # Lobby: registration, host, disconnections
    # --------------------------------------------------

    @staticmethod
    def _clean_username(username):
        if not isinstance(username, str):
            raise GameError("INVALID_USERNAME", "Username must be text.")
        name = " ".join(username.split())
        if not name:
            raise GameError("INVALID_USERNAME", "Username cannot be empty.")
        if len(name) > MAX_USERNAME_LENGTH:
            raise GameError(
                "INVALID_USERNAME",
                f"Username must be at most {MAX_USERNAME_LENGTH} characters.",
            )
        if not name.isprintable():
            raise GameError(
                "INVALID_USERNAME", "Username has invalid characters."
            )
        return name

    def add_player(self, username):
        """
        TODO 4 - Register a player in the lobby.

        Returns (player, events). Raises GameError if the game already
        started, the lobby is full, or the username is invalid / taken.
        """
        if self.phase != LOBBY:
            raise GameError(
                "GAME_IN_PROGRESS",
                "A game is already in progress. Please try again later.",
            )
        if len(self.players) >= MAX_PLAYERS:
            raise GameError(
                "LOBBY_FULL",
                f"The lobby is full ({MAX_PLAYERS} players).",
            )

        name = self._clean_username(username)

        if any(p.username.lower() == name.lower()
               for p in self.players.values()):
            raise GameError(
                "USERNAME_TAKEN", f"The username '{name}' is already taken."
            )

        player = Player(
            player_id=self._next_player_id,
            username=name,
            is_host=not any(p.is_host for p in self.players.values()),
        )
        self._next_player_id += 1
        self.players[player.player_id] = player

        events = [
            _to_player(player.player_id, {
                "type": "WELCOME",
                "player_id": player.player_id,
                "username": player.username,
                "is_host": player.is_host,
                "phase": self.phase,
                "min_players": MIN_PLAYERS,
                "max_players": MAX_PLAYERS,
                "message": f"Welcome to HELL WEEK, {player.username}!",
            }),
            _to_all(self._player_list_message()),
            _to_all(_announcement(f"{player.username} joined the lobby.")),
        ]
        return player, events

    def _assign_host(self):
        """Give host to the earliest-joined connected player if none."""
        if any(p.is_host for p in self.players.values()):
            return None
        for player in self.players.values():
            if player.connected:
                player.is_host = True
                return player
        return None

    def remove_player(self, player_id):
        """
        TODO 11 - Handle a disconnected player.

        Lobby: the player is removed and host moves on if needed.
        In game: a living player is eliminated, pending actions are
        discarded, and the win condition / phase completion is rechecked.
        """
        player = self.players.get(player_id)
        if player is None:
            return []

        player.connected = False

        # ---- Lobby ------------------------------------------------
        if self.phase == LOBBY:
            del self.players[player_id]
            new_host = self._assign_host() if player.is_host else None
            events = [
                _to_all(self._player_list_message()),
                _to_all(_announcement(f"{player.username} left the lobby.")),
            ]
            if new_host is not None:
                events.append(_to_all(_announcement(
                    f"{new_host.username} is now the host."
                )))
            return events

        # ---- Nothing to resolve -----------------------------------
        if self.phase == GAME_OVER or not player.alive:
            return [_to_all(self._player_list_message())]

        # ---- Living player leaves mid-game ------------------------
        events = self._eliminate(player, REASON_DISCONNECTED)
        events.append(_to_all(_announcement(
            f"{player.username} disconnected and is out of the game."
        )))
        events.append(_to_all(self._player_list_message()))

        winner = self._check_winner()
        if winner:
            return events + self._end_game(winner)

        if self.phase == NIGHT and self._night_complete():
            events += self._resolve_night()
        elif self.phase == VOTING and self._voting_complete():
            events += self._resolve_voting()
        return events

    # --------------------------------------------------
    # Starting the game, roles  (TODO 2, 3)
    # --------------------------------------------------

    def start_game(self, player_id):
        """Host starts the game: assign roles and begin round 1."""
        player = self._require_player(player_id)

        if self.phase != LOBBY:
            raise GameError("INVALID_PHASE", "The game has already started.")
        if not player.is_host:
            raise GameError("NOT_HOST", "Only the host can start the game.")
        if len(self.players) < MIN_PLAYERS:
            raise GameError(
                "NOT_ENOUGH_PLAYERS",
                f"At least {MIN_PLAYERS} players are required "
                f"({len(self.players)} connected).",
            )

        self._assign_roles()

        events = [_to_all(_announcement(
            "The game has started! Roles have been assigned privately."
        ))]
        for p in self.players.values():
            events.append(_to_player(p.player_id, {
                "type": "ROLE",
                "role": p.role,
                "description": ROLE_DESCRIPTIONS[p.role],
            }))
        events.append(_to_all(self._player_list_message()))
        events += self._begin_night()
        return events

    def _assign_roles(self):
        """
        One Unshowered, one Safe Guard, one Hygiene Inspector,
        everyone else a Civilian (regular = total_players - 3).
        """
        ids = list(self.players)
        self.rng.shuffle(ids)
        special = [UNSHOWERED, SAFE_GUARD, HYGIENE_INSPECTOR]
        for index, player_id in enumerate(ids):
            self.players[player_id].role = (
                special[index] if index < len(special) else CIVILIAN
            )

    # --------------------------------------------------
    # Night phase  (TODO 4, 5, 6)
    # --------------------------------------------------

    def _begin_night(self):
        self.round += 1
        self._set_phase(NIGHT)
        self.night_submissions = {}
        self.votes = {}
        self._night_eligible = {
            p.player_id for p in self.living_players()
            if p.role in ROLE_ACTIONS
        }

        events = [_to_all(self._phase_message())]
        for player_id in sorted(self._night_eligible):
            events.append(_to_player(
                player_id, self._prompt_message(self.players[player_id])
            ))
        return events

    def _prompt_message(self, player):
        action = ROLE_ACTIONS[player.role]
        texts = {
            ACTION_INFECT: "Choose a student to infect tonight.",
            ACTION_PROTECT: "Choose a student to protect tonight.",
            ACTION_INVESTIGATE: (
                "You suspect someone hasn't been showering. "
                "Select a student to investigate tonight."
            ),
        }
        targets = [
            {"player_id": p.player_id, "username": p.username}
            for p in self.living_players()
            # Only the Safe Guard may target themselves.
            if action == ACTION_PROTECT or p.player_id != player.player_id
        ]
        return {
            "type": "PRIVATE_PROMPT",
            "action": action,
            "round": self.round,
            "message": texts[action],
            "targets": targets,
            "duration": self.durations[NIGHT],
        }

    def submit_night_action(self, player_id, target, action=None,
                            round_number=None):
        """
        Validate and record one night action. The action type comes from
        the player's role; `action` / `round_number` are optional
        client-supplied hints that must match or the request is rejected.
        """
        player = self._require_player(player_id)

        if self.phase != NIGHT:
            raise GameError(
                "INVALID_PHASE", "Night actions are only allowed at night."
            )
        if not player.alive:
            raise GameError(
                "PLAYER_ELIMINATED", "Eliminated players cannot act."
            )

        required = ROLE_ACTIONS.get(player.role)
        if required is None:
            raise GameError(
                "UNAUTHORIZED", "Your role has no night action."
            )
        if action is not None and action != required:
            raise GameError(
                "UNAUTHORIZED", f"Your role can only {required} at night."
            )
        if round_number is not None and round_number != self.round:
            raise GameError(
                "OUTDATED", "That action is for a different round."
            )
        if player_id in self.night_submissions:
            raise GameError(
                "DUPLICATE_ACTION", "You already acted tonight."
            )

        target_player = self.find_player(target)
        if target_player is None or not target_player.alive:
            raise GameError(
                "INVALID_TARGET", "Choose a living student as your target."
            )
        if target_player.player_id == player_id and required != ACTION_PROTECT:
            raise GameError(
                "INVALID_TARGET", "You cannot target yourself."
            )

        self.night_submissions[player_id] = target_player.player_id

        events = [_to_player(player_id, {
            "type": "ACTION_ACK",
            "action": required,
            "round": self.round,
            "target": target_player.player_id,
            "target_name": target_player.username,
            "message": "Action received.",
        })]

        if required == ACTION_INVESTIGATE:
            is_unshowered = target_player.role == UNSHOWERED
            verdict = "is" if is_unshowered else "is not"
            events.append(_to_player(player_id, {
                "type": "INVESTIGATION_RESULT",
                "round": self.round,
                "target": target_player.player_id,
                "target_name": target_player.username,
                "is_unshowered": is_unshowered,
                "message": (
                    f"{target_player.username} {verdict} "
                    "the Unshowered Student."
                ),
            }))

        if self._night_complete():
            events += self._resolve_night()
        return events

    def _night_complete(self):
        return all(
            pid in self.night_submissions
            for pid in self._night_eligible
            if self.players[pid].alive
        )

    def _resolve_night(self):
        """Apply infection / protection and move on."""
        infect_target = None
        protect_target = None
        for player_id, target_id in self.night_submissions.items():
            role = self.players[player_id].role
            if role == UNSHOWERED:
                infect_target = target_id
            elif role == SAFE_GUARD:
                protect_target = target_id

        victim = None
        if infect_target is not None:
            target = self.players[infect_target]
            if target.alive and infect_target != protect_target:
                victim = target

        events = []
        if victim is not None:
            events += self._eliminate(victim, REASON_INFECTED)
            outcome = f"{victim.username} was infected and eliminated."
        else:
            # Deliberately identical whether nobody was targeted or the
            # Safe Guard saved someone: no role information is leaked.
            outcome = "Everyone survived the night!"

        self.night_submissions = {}
        events.append(_to_all(self._player_list_message()))
        events.append(_to_all(_announcement(outcome)))

        winner = self._check_winner()
        if winner:
            return events + self._end_game(winner)
        return events + self._begin_discussion()

    # --------------------------------------------------
    # Discussion phase
    # --------------------------------------------------

    def _begin_discussion(self):
        self._set_phase(DISCUSSION)
        return [
            _to_all(self._phase_message()),
            _to_all(_announcement(
                "Discussion has begun. Share what you know!"
            )),
        ]

    def handle_chat(self, player_id, text):
        player = self._require_player(player_id)

        if self.phase != DISCUSSION:
            raise GameError(
                "INVALID_PHASE",
                "Chat is only enabled during the discussion stage.",
            )
        if not player.alive:
            raise GameError(
                "PLAYER_ELIMINATED", "Eliminated players cannot chat."
            )
        if not isinstance(text, str):
            raise GameError("INVALID_MESSAGE", "Chat message must be text.")

        text = " ".join(text.split())
        if not text:
            raise GameError("INVALID_MESSAGE", "Chat message is empty.")
        if len(text) > MAX_CHAT_LENGTH:
            raise GameError(
                "INVALID_MESSAGE",
                f"Chat message is too long (max {MAX_CHAT_LENGTH}).",
            )

        return [_to_all({
            "type": "CHAT",
            "sender_id": player.player_id,
            "sender": player.username,
            "message": text,
        })]

    # --------------------------------------------------
    # Voting phase  (TODO 7, 8)
    # --------------------------------------------------

    def _begin_voting(self):
        self._set_phase(VOTING)
        self.votes = {}
        return [
            _to_all(self._phase_message()),
            _to_all(_announcement("Voting has begun. Cast your vote!")),
        ]

    def submit_vote(self, player_id, target):
        player = self._require_player(player_id)

        if self.phase != VOTING:
            raise GameError(
                "INVALID_PHASE", "Voting is not open right now."
            )
        if not player.alive:
            raise GameError(
                "PLAYER_ELIMINATED", "Eliminated players cannot vote."
            )
        if player_id in self.votes:
            raise GameError("DUPLICATE_VOTE", "You already voted.")

        target_player = self.find_player(target)
        if target_player is None or not target_player.alive:
            raise GameError(
                "INVALID_TARGET", "Vote for a living student."
            )
        if target_player.player_id == player_id:
            raise GameError(
                "INVALID_TARGET", "You cannot vote for yourself."
            )

        self.votes[player_id] = target_player.player_id

        events = [_to_player(player_id, {
            "type": "ACTION_ACK",
            "action": ACTION_VOTE,
            "round": self.round,
            "target": target_player.player_id,
            "target_name": target_player.username,
            "message": "Vote received.",
        })]

        if self._voting_complete():
            events += self._resolve_voting()
        return events

    def _voting_complete(self):
        return all(p.player_id in self.votes for p in self.living_players())

    def _resolve_voting(self):
        """Tally votes. Ties and empty ballots eliminate nobody."""
        tally = Counter()
        for target_id in self.votes.values():
            target = self.players.get(target_id)
            if target is not None and target.alive:
                tally[target_id] += 1

        eliminated = None
        top = 0
        if not tally:
            text = "No valid votes were cast. Nobody was eliminated."
        else:
            top = max(tally.values())
            leaders = [pid for pid, count in tally.items() if count == top]
            if len(leaders) > 1:
                text = "The vote ended in a tie. Nobody was eliminated."
            else:
                eliminated = self.players[leaders[0]]
                text = None  # filled in after the elimination below

        named_tally = {
            self.players[pid].username: count
            for pid, count in tally.items()
        }

        events = []
        if eliminated is not None:
            events += self._eliminate(eliminated, REASON_VOTED_OUT)
            text = (
                f"{eliminated.username} was voted out "
                f"with {top} vote{'s' if top != 1 else ''}."
            )

        self.votes = {}
        events.append(_to_all(_announcement(text, tally=named_tally)))
        events.append(_to_all(self._player_list_message()))

        winner = self._check_winner()
        if winner:
            return events + self._end_game(winner)
        return events + self._begin_night()

    # --------------------------------------------------
    # Eliminations and winning conditions  (TODO 9, 10)
    # --------------------------------------------------

    def _eliminate(self, player, reason):
        player.alive = False
        player.elimination_reason = reason
        # Pending actions of an eliminated player are discarded.
        self.night_submissions.pop(player.player_id, None)
        self.votes.pop(player.player_id, None)
        return [_to_all({
            "type": "ELIMINATED",
            "player_id": player.player_id,
            "username": player.username,
            "reason": reason,
            "round": self.round,
        })]

    def _check_winner(self):
        """
        Students win when the Unshowered Student is gone.
        The Unshowered wins when living Unshowered >= living opponents.
        """
        living = self.living_players()
        unshowered = [p for p in living if p.role == UNSHOWERED]
        others = len(living) - len(unshowered)

        if not unshowered:
            return TEAM_STUDENTS
        if len(unshowered) >= others:
            return TEAM_UNSHOWERED
        return None

    # --------------------------------------------------
    # Game over and results  (TODO 12)
    # --------------------------------------------------

    def get_results(self):
        """Final results with every role revealed."""
        if self.winner == TEAM_STUDENTS:
            message = (
                "The Unshowered Student has been found! "
                "The Komsai Students win!"
            )
        else:
            message = (
                "The Unshowered Student has infected the dorm! "
                "The Unshowered Student wins!"
            )
        return {
            "winner": self.winner,
            "message": message,
            "rounds": self.round,
            "players": [
                {
                    "player_id": p.player_id,
                    "username": p.username,
                    "role": p.role,
                    "alive": p.alive,
                    "status": self._status(p),
                }
                for p in self.players.values()
            ],
        }

    def _end_game(self, winner):
        self.winner = winner
        self._set_phase(GAME_OVER)
        self.night_submissions = {}
        self.votes = {}

        game_over = {"type": "GAME_OVER"}
        game_over.update(self.get_results())
        return [
            _to_all(self._phase_message()),
            _to_all(game_over),
        ]

    # --------------------------------------------------
    # Phase timer expiry
    # --------------------------------------------------

    def on_timeout(self):
        """Called by server.py when the current phase's timer expires."""
        if self.phase == NIGHT:
            return self._resolve_night()
        if self.phase == DISCUSSION:
            return self._begin_voting()
        if self.phase == VOTING:
            return self._resolve_voting()
        return []