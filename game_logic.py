"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Tambolero, Marinelle Joan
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

NIGHT_DURATION = 20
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

# Reasons for elimination (sent in ELIMINATED messages)
REASON_INFECTED = "INFECTION"
REASON_VOTED_OUT = "VOTE"
REASON_DISCONNECTED = "DISCONNECT"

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


# sends a message to all players
def _to_all(message):
    return (BROADCAST, message)

# sends a message to one player
def _to_player(player_id, message):
    return (player_id, message)

# sends a text announcement to players  
def _announcement(text, **extra):
    message = {"type": "ANNOUNCEMENT", "message": text}
    message.update(extra)
    return message


# ==================================================
# 6. PLAYER STATE = defines player data structure and attributes
# ==================================================

@dataclass
class Player:
    """One registered player."""

    player_id: str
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
        self._next_player_id = 1   # first joined player assigned to ID 1

        self.phase = LOBBY
        self.round = 0
        
        # Increases on every phase change.
        # server.py uses it to ignore old phase timers.
        self.phase_id = 0
        self.winner = None

        self.night_submissions = {}   # player_id -> target_id
        self._night_eligible = set()  # special roles alive at night start
        self.votes = {}               # voter_id -> target_id
        self.restart_ready = set()    # connected non-hosts ready for another game

    # --------------------------------------------------
    # Queries; player lookups; internal validation
    # --------------------------------------------------

    def phase_duration(self):
        """Duration in seconds of the current phase."""
        return self.durations.get(self.phase, 0)

    def living_players(self):
        """Players who are alive in the current game."""
        return [p for p in self.players.values() if p.alive]

    def get_player(self, player_id):
        """Get a player by ID, returning None if absent."""
        return self.players.get(player_id)

    def find_player(self, player_id):
        """Look up a target only if its ID is a string."""
        if not isinstance(player_id, str):
            return None
        return self.players.get(player_id)

    

    def _require_player(self, player_id):
        """Player lookup and validation."""
        player = self.players.get(player_id)
        if player is None:
            raise GameError("UNKNOWN_PLAYER", "You are not registered.")
        return player
    
    
    def _require_round(self, round_number):     
        """Round validation."""          
        if (
            isinstance(round_number, bool)
            or not isinstance(round_number, int)
            or round_number != self.round
        ):
            raise GameError("INVALID_ROUND", "Round number does not match the current round.")

    def _require_alive(self, player, action):
        """Player state validation"""
        if not player.alive:
            raise GameError(
                "PLAYER_ELIMINATED",
                f"Eliminated players cannot {action}.",
            )

    def _require_living_target(
        self,
        target,
        allow_self=False,
        player_id=None,
        invalid_text="Choose a living student as your target.",
    ):
        target_player = self.find_player(target)
        if target_player is None or not target_player.alive:
            raise GameError("INVALID_TARGET", invalid_text)
        if not allow_self and target_player.player_id == player_id:
            raise GameError("INVALID_TARGET", "You cannot target yourself.")
        return target_player

    # --------------------------------------------------
    # Message builders
    # --------------------------------------------------

    def _player_list_message(self):
        """Build player list message with host and connected count."""
        host = next((p for p in self.players.values() if p.is_host), None)
        return {
            "type": "PLAYER_LIST",
            "count": sum(p.connected for p in self.players.values()),
            "host_id": host.player_id if host else None,
            "players": [
                {
                    "id": p.player_id,
                    "username": p.username,
                    "alive": p.alive,
                    "connected": p.connected,
                }
                for p in self.players.values()
            ],
        }

    def _restart_status_message(self):
        """Build a message with the number of connected players ready to restart."""
        connected = [p for p in self.players.values() if p.connected]
        ready_ids = sorted(
            p.player_id for p in connected
            if p.player_id in self.restart_ready and not p.is_host
        )
        host_connected = any(p.is_host for p in connected)
        return {
            "type": "RESTART_STATUS",
            "ready_player_ids": ready_ids,
            "ready_count": len(ready_ids) + (1 if host_connected else 0),
            "connected_count": len(connected),
        }

    def _phase_message(self):
        """Build a message with the current phase, round, and duration."""
        return {
            "type": "PHASE",
            "phase": self.phase,
            "round": self.round,
            "duration": self.phase_duration(),
        }

    def _set_phase(self, phase):
        """Set the phase and advance the timer identifier."""
        self.phase = phase
        self.phase_id += 1

    # --------------------------------------------------
    # Lobby: registration, host, disconnections
    # --------------------------------------------------

    # Validate and clean a username string.  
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
        Register a player in the lobby or between finished games.

        Returns (player, events). Raises GameError if a game is in
        progress, the lobby is full, or the username is invalid / taken.
        """
        final_results = None
        if self.phase == GAME_OVER:
            final_results = {"type": "GAME_OVER"}
            final_results.update(self.get_results())

        # Rejects joining during active game 
        if self.phase not in (LOBBY, GAME_OVER):
            raise GameError(
                "GAME_ALREADY_STARTED",
                "A game is already in progress. Please try again later.",
            )

        # Remove disconnected players from previous game
        if self.phase == GAME_OVER:
            self.players = {
                pid: p for pid, p in self.players.items() if p.connected
            }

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


        # Create a new player and assign host if needed
        player = Player(
            player_id=f"p{self._next_player_id}",
            username=name,
            is_host=not any(p.is_host for p in self.players.values()),
        )

        # Increment next player ID and add to payer dictionary
        self._next_player_id += 1
        self.players[player.player_id] = player

        events = [
            _to_player(player.player_id, {
                "type": "WELCOME",
                "player_id": player.player_id,
            }),
            _to_all(self._player_list_message()),
            _to_all(_announcement(f"{player.username} joined the lobby.")),
        ]

        # Tell everyone it is still the lobby/phase status
        if self.phase == LOBBY:
            events.insert(1, _to_all(self._phase_message()))

        # If the game is over, send the final results and update restart status
        else:
            events.extend([
                _to_player(player.player_id, self._phase_message()),
                _to_player(player.player_id, final_results),
            ])

            # If the new player is not the host, add them to the restart_ready set
            if not player.is_host:
                self.restart_ready.add(player.player_id)
            events.append(_to_all(self._restart_status_message()))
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
        Handle a disconnected player.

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

        # ---- Game over -------------------------------------------
        if self.phase == GAME_OVER:
            self.restart_ready.discard(player_id)
            was_host = player.is_host
            del self.players[player_id]
            if was_host:
                for current in self.players.values():
                    current.is_host = False
                new_host = self._assign_host()
                if new_host is not None:
                    self.restart_ready.discard(new_host.player_id)
            return [
                _to_all(self._player_list_message()),
                _to_all(self._restart_status_message()),
            ]

        # ---- Nothing to resolve -----------------------------------
        if not player.alive:
            return [_to_all(self._player_list_message())]

        # ---- Living player leaves mid-game ------------------------
        events = self._eliminate(player, REASON_DISCONNECTED)
        events.append(_to_all(_announcement(
            f"{player.username} disconnected and is out of the game."
        )))
        events.append(_to_all(self._player_list_message()))

        # Checks whether disconnection can cause either team to win
        winner = self._check_winner()
        if winner:
            return events + self._end_game(winner)

        # Discard action made by disconnected player
        events += self._discard_pending(player_id)

        # Resolve phase immediately
        if self.phase == NIGHT and self._night_complete():
            events += self._resolve_night()
        elif self.phase == VOTING and self._voting_complete():
            events += self._resolve_voting()
        return events

    
    def _discard_pending(self, gone_id):
        """
        Drop the actions and votes made by or targeting a player who
        left, and let the affected players choose again.
        """
        events = []

        # Remove disconnected player's own night action and daytime vote
        self.night_submissions.pop(gone_id, None)
        self.votes.pop(gone_id, None)

        # Checks remaining night actions
        for actor_id, target_id in list(self.night_submissions.items()):
            actor = self.players[actor_id]

            # An investigation result is already delivered, so it stands.
            if target_id == gone_id and actor.role != HYGIENE_INSPECTOR:
                del self.night_submissions[actor_id]
                events.append(_to_player(actor_id, self._prompt_message(actor)))

        for voter_id, target_id in list(self.votes.items()):
            if target_id == gone_id:
                del self.votes[voter_id]
                events.append(_to_player(voter_id, {
                    "type": "ERROR",
                    "code": "INVALID_TARGET",
                    "message": "Your chosen player left. Please vote again.",
                }))
        return events

    # --------------------------------------------------
    # Starting the game, roles  
    # --------------------------------------------------

    def start_game(self, player_id):
        """Host starts the game: assign roles and begin round 1."""
        player = self._require_player(player_id)

        # A host who joined after the last game uses Start Game.
        if self.phase == GAME_OVER:
            return self.restart_game(player_id)


        # Reject starting if the game is in progress
        if self.phase != LOBBY:
            raise GameError(
                "GAME_ALREADY_STARTED",
                "The game has already started.",
            )

        # Who can start the game and checks for valid player count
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

        # Send each player their private role
        for p in self.players.values():
            events.append(_to_player(p.player_id, {
                "type": "ROLE",
                "role": p.role,
            }))

        # Broadcast playerlist
        events.append(_to_all(self._player_list_message()))
        events += self._begin_night()
        return events



    def mark_restart_ready(self, player_id):
        """Record a non-host player's choice to join the next game."""
        player = self._require_player(player_id)


        if self.phase != GAME_OVER:
            raise GameError(
                "GAME_NOT_OVER",
                "You can choose to play again after the game ends.",
            )
        if player.is_host:
            raise GameError(
                "HOST_RESTARTS_GAME",
                "The host starts the next game with the Restart Game button.",
            )
        if not player.connected:
            raise GameError(
                "PLAYER_DISCONNECTED",
                "Reconnect before playing again.",
            )

        # Records player that are ready to restart
        self.restart_ready.add(player_id)
        return [
            _to_all(self._restart_status_message()),
            _to_all(_announcement(f"{player.username} is ready to play again.")),
        ]


    def restart_game(self, player_id):
        """Start a fresh game after connected non-hosts opt in."""
        if self.phase != GAME_OVER:
            raise GameError("GAME_NOT_OVER", "The current game has not ended.")

        player = self._require_player(player_id)
        if not player.is_host:
            raise GameError("NOT_HOST", "Only the host can restart the game.")

        connected = [p for p in self.players.values() if p.connected]
        if len(connected) < MIN_PLAYERS:
            raise GameError(
                "NOT_ENOUGH_PLAYERS",
                f"At least {MIN_PLAYERS} players must be connected.",
            )

        # List of players that are not ready to restart
        not_ready = [
            p.username for p in connected
            if p.player_id != player_id
            and p.player_id not in self.restart_ready
        ]
        if not_ready:
            raise GameError(
                "PLAYERS_NOT_READY",
                "Wait for connected players to choose Play Again or Quit.",
            )


        # Resets the game (everythiing from the states, list of players, etc.) ebfore restarting
        self.players = {p.player_id: p for p in connected}
        for current in self.players.values():
            current.is_host = current.player_id == player_id
            current.alive = True
            current.role = None
            current.elimination_reason = None

        self.round = 0
        self.winner = None
        self.night_submissions.clear()
        self._night_eligible.clear()
        self.votes.clear()
        self.restart_ready.clear()
        self.phase = LOBBY
        return self.start_game(player_id)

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
    # Night phase 
    # --------------------------------------------------

    def _begin_night(self):
        """Start a new round and prompt eligible living special roles."""
        self.round += 1
        self._set_phase(NIGHT)
        self.night_submissions = {}

        # Set of players who have an action role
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
        """Build a private action prompt with valid living targets."""
        action = ROLE_ACTIONS[player.role]
        targets = [
            p.player_id for p in self.living_players()

            # Only the Safe Guard may target themselves.
            if action == ACTION_PROTECT or p.player_id != player.player_id
        ]
        return {
            "type": "PRIVATE_PROMPT",
            "action": action,
            "round": self.round,
            "targets": targets,
        }

    def submit_night_action(self, player_id, target, round_number):
        """
        Validate and record one night action. The action type comes from
        the player's role. The client-supplied round must match the
        current round.
        """
        player = self._require_player(player_id)

        if self.phase != NIGHT:
            raise GameError(
                "INVALID_PHASE", "Night actions are only allowed at night."
            )
        self._require_alive(player, "act")

        required = ROLE_ACTIONS.get(player.role)
        if required is None:
            raise GameError(
                "UNAUTHORIZED", "Your role has no night action."
            )

        self._require_round(round_number)
        
        if player_id in self.night_submissions:
            raise GameError(
                "DUPLICATE_ACTION", "You already acted tonight."
            )

        target_player = self._require_living_target(
            target,
            allow_self=required == ACTION_PROTECT,
            player_id=player_id,
        )

        self.night_submissions[player_id] = target_player.player_id

        events = [_to_player(player_id, {
            "type": "ACTION_ACK",
            "action": "NIGHT_ACTION",
            "round": self.round,
        })]

        if required == ACTION_INVESTIGATE:
            is_unshowered = target_player.role == UNSHOWERED
            events.append(_to_player(player_id, {
                "type": "INVESTIGATION_RESULT",
                "round": self.round,
                "target": target_player.player_id,
                "is_unshowered": is_unshowered,
            }))

        if self._night_complete():
            events += self._resolve_night()
        return events

    def _night_complete(self):
        """Check whether all remaining eligible players have acted."""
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

        # Check if the applied infection caused a team to win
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

    def handle_chat(self, player_id, text, round_number):
        """Validate and broadcast a living player’s discussion message."""
        player = self._require_player(player_id)

        if self.phase != DISCUSSION:
            raise GameError(
                "INVALID_PHASE",
                "Chat is only enabled during the discussion stage.",
            )
        
        self._require_round(round_number)
        self._require_alive(player, "chat")
        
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
            "player_id": player.player_id,
            "username": player.username,
            "message": text,
            "round": self.round,
        })]

    # --------------------------------------------------
    # Voting phase  
    # --------------------------------------------------

    def _begin_voting(self):
        self._set_phase(VOTING)
        self.votes = {}
        return [
            _to_all(self._phase_message()),
            _to_all(_announcement("Voting has begun. Cast your vote!")),
        ]

    def submit_vote(self, player_id, target, round_number):
        """Validate and record a vote, resolving voting when complete."""
        player = self._require_player(player_id)

        if self.phase != VOTING:
            raise GameError(
                "INVALID_PHASE", "Voting is not open right now."
            )
        self._require_round(round_number)
        self._require_alive(player, "vote")
        
        if player_id in self.votes:
            raise GameError("DUPLICATE_VOTE", "You already voted.")

        target_player = self._require_living_target(
            target,
            player_id=player_id,
            invalid_text="Vote for a living student.",
        )

        self.votes[player_id] = target_player.player_id

        events = [_to_player(player_id, {
            "type": "ACTION_ACK",
            "action": ACTION_VOTE,
            "round": self.round,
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

        events = []
        top = max(tally.values(), default=0)
        leaders = [pid for pid, count in tally.items() if count == top]

        if not leaders:
            text = "No valid votes were cast. Nobody was eliminated."
        elif len(leaders) > 1:
            text = "The vote ended in a tie. Nobody was eliminated."
        else:
            eliminated = self.players[leaders[0]]
            events += self._eliminate(eliminated, REASON_VOTED_OUT)
            text = (
                f"{eliminated.username} was voted out "
                f"with {top} vote{'s' if top != 1 else ''}."
            )

        self.votes = {}
        events.append(_to_all(_announcement(text)))
        events.append(_to_all(self._player_list_message()))

        winner = self._check_winner()
        if winner:
            return events + self._end_game(winner)
        return events + self._begin_night()

    # --------------------------------------------------
    # Eliminations and winning conditions 
    # --------------------------------------------------

    def _eliminate(self, player, reason):
        """Mark a player eliminated and discard affected actions and votes."""
        player.alive = False
        player.elimination_reason = reason
        return [_to_all({
            "type": "ELIMINATED",
            "player_id": player.player_id,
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
    # Game over and results
    # --------------------------------------------------

    def get_results(self):
        """Final results with every role revealed."""
        return {
            "winner": self.winner,
            "players": [
                {
                    "id": p.player_id,
                    "username": p.username,
                    "role": p.role,
                    "alive": p.alive,
                }
                for p in self.players.values()
            ],
        }

    def _end_game(self, winner):
        self.winner = winner
        self._set_phase(GAME_OVER)
        self.night_submissions = {}
        self.votes = {}
        self.restart_ready.clear()

        game_over = {"type": "GAME_OVER"}
        game_over.update(self.get_results())
        return [
            _to_all(self._phase_message()),
            _to_all(game_over),
            _to_all(self._restart_status_message()),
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
