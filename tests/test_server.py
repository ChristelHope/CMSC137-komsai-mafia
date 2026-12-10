"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope
Module: Automated Server Networking Testing

Tests actual TCP communication between the
GameServer and GameClient implementations,
including public and private message delivery.
"""

import unittest
import queue
import socket
import time

from server import GameServer
from client import GameClient
from game_logic import TEAM_STUDENTS

from protocol import (
    LOCAL_HOST,
    MIN_PLAYERS,
    MAX_PLAYERS,
    encode_message,
    decode_message
)


class TestServerNetworking(unittest.TestCase):

    # ==========================================
    # TEST SETUP AND CLEANUP
    # ==========================================

    def setUp(self):

        self.clients = []

        # Port 0 lets the operating system assign
        # an available port automatically.
        self.server = GameServer(
            host=LOCAL_HOST,
            port=0,
            durations={
                "night_duration": 120,
                "discussion_duration": 120,
                "voting_duration": 120
            }
        )

        self.server.start()
        self.addCleanup(self.cleanup_connections)

    def cleanup_connections(self):
        """Disconnect all clients and stop the server."""

        try:
            for client in self.clients:
                client.disconnect()
        finally:
            self.server.shutdown()

    # ==========================================
    # HELPER METHODS
    # ==========================================

    def connect_client(self, username):
        """Create and connect a real TCP client."""

        client = GameClient()
        self.clients.append(client)

        client.connect(
            LOCAL_HOST,
            self.server.port,
            username
        )

        return client

    def wait_for_message(
        self,
        client,
        message_type,
        timeout=5,
        predicate=None
    ):
        """Wait for a specific server message."""

        deadline = time.monotonic() + timeout

        while True:

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                self.fail(
                    f"Timed out waiting for {message_type}"
                )

            try:
                message = client.incoming_messages.get(
                    timeout=remaining
                )

            except queue.Empty:
                self.fail(
                    f"Did not receive {message_type}"
                )

            if message["type"] == message_type:

                if predicate is None or predicate(message):
                    return message

    def register_client(self, username):
        """Connect and confirm successful registration."""

        client = self.connect_client(username)

        welcome = self.wait_for_message(
            client,
            "WELCOME"
        )

        return client, welcome["player_id"]

    def create_lobby(self, count=MIN_PLAYERS):
        """Register multiple clients."""

        players = []

        for i in range(count):

            client, player_id = self.register_client(
                f"Player{i + 1}"
            )

            players.append((client, player_id))

        return players

    def start_match(self):
        """Start a match and collect private roles."""

        players = self.create_lobby()

        host_client = players[0][0]

        host_client.send({
            "type": "START_GAME"
        })

        roles = {}

        for client, player_id in players:

            message = self.wait_for_message(
                client,
                "ROLE"
            )

            roles[player_id] = message["role"]

            self.wait_for_message(
                client,
                "PHASE",
                predicate=lambda m: m["phase"] == "NIGHT"
            )

        return players, roles

    def advance_phase(self):
        """
        Simulate timer expiration while holding
        the server's shared-state lock.

        Avoids waiting for real phase durations.
        """

        with self.server.lock:

            events = self.server.game.on_timeout()

            self.server._dispatch(events)
            self.server._sync_timer()

    def assert_error(self, client, expected_code):
        """Verify a server-generated error response."""

        message = self.wait_for_message(
            client,
            "ERROR"
        )

        self.assertEqual(
            message["code"],
            expected_code
        )

    # ==========================================
    # SERVER STARTUP AND REGISTRATION
    # ==========================================

    def test_server_startup(self):

        self.assertTrue(
            self.server.running.is_set()
        )

        self.assertGreater(
            self.server.port,
            0
        )

    def test_successful_registration(self):

        client, player_id = self.register_client(
            "Player1"
        )

        self.assertTrue(client.is_connected)
        self.assertEqual(player_id, "p1")

    def test_unique_player_ids(self):

        players = self.create_lobby(3)

        ids = [
            player_id
            for client, player_id in players
        ]

        self.assertEqual(
            len(set(ids)),
            3
        )

    def test_duplicate_username_rejected(self):

        self.register_client("Player1")

        duplicate = self.connect_client("player1")

        self.assert_error(
            duplicate,
            "USERNAME_TAKEN"
        )

        self.wait_for_message(
            duplicate,
            "LOCAL_DISCONNECTED"
        )

    def test_invalid_username_rejected(self):

        client = self.connect_client("A" * 21)

        self.assert_error(
            client,
            "INVALID_USERNAME"
        )

        self.wait_for_message(
            client,
            "LOCAL_DISCONNECTED"
        )

    def test_lobby_capacity(self):

        self.create_lobby(MAX_PLAYERS)

        extra_client = self.connect_client(
            "ExtraPlayer"
        )

        self.assert_error(
            extra_client,
            "LOBBY_FULL"
        )

    def test_late_joiner_receives_game_over_and_waits_for_host(self):
        self.create_lobby()

        with self.server.lock:
            events = self.server.game._end_game(TEAM_STUDENTS)
            self.server._dispatch(events)

        newcomer, player_id = self.register_client("LatePlayer")
        phase = self.wait_for_message(
            newcomer,
            "PHASE",
            predicate=lambda message: message["phase"] == "GAME_OVER",
        )
        results = self.wait_for_message(newcomer, "GAME_OVER")
        restart_status = self.wait_for_message(newcomer, "RESTART_STATUS")

        self.assertEqual(phase["phase"], "GAME_OVER")
        self.assertEqual(len(results["players"]), MIN_PLAYERS)
        self.assertIn(player_id, restart_status["ready_player_ids"])

    # ==========================================
    # LOBBY BROADCASTS AND HOST PERMISSIONS
    # ==========================================

    def test_player_list_broadcast(self):

        first, first_id = self.register_client(
            "Player1"
        )

        second, second_id = self.register_client(
            "Player2"
        )

        for client in [first, second]:

            message = self.wait_for_message(
                client,
                "PLAYER_LIST",
                predicate=lambda m: m["count"] == 2
            )

            self.assertEqual(
                message["host_id"],
                first_id
            )

            ids = {
                player["id"]
                for player in message["players"]
            }

            self.assertEqual(
                ids,
                {first_id, second_id}
            )

    def test_host_transfer_after_disconnect(self):

        first, first_id = self.register_client(
            "Player1"
        )

        second, second_id = self.register_client(
            "Player2"
        )

        first.disconnect()

        message = self.wait_for_message(
            second,
            "PLAYER_LIST",
            predicate=lambda m: m["count"] == 1
        )

        self.assertEqual(
            message["host_id"],
            second_id
        )

    def test_non_host_cannot_start(self):

        players = self.create_lobby()

        non_host = players[1][0]

        non_host.send({
            "type": "START_GAME"
        })

        self.assert_error(
            non_host,
            "NOT_HOST"
        )

    def test_insufficient_players(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "START_GAME"
        })

        self.assert_error(
            client,
            "NOT_ENOUGH_PLAYERS"
        )

    # ==========================================
    # MESSAGE VALIDATION
    # ==========================================

    def test_unsupported_message_type(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "UNKNOWN_MESSAGE"
        })

        self.assert_error(
            client,
            "INVALID_MESSAGE"
        )

    def test_repeated_join_rejected(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "JOIN",
            "username": "AnotherPlayer"
        })

        self.assert_error(
            client,
            "INVALID_MESSAGE"
        )

    def test_missing_chat_round(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "CHAT",
            "message": "Hello!"
        })

        self.assert_error(
            client,
            "INVALID_ROUND"
        )

    def test_missing_vote_target(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "VOTE",
            "round": 1
        })

        self.assert_error(
            client,
            "INVALID_TARGET"
        )

    def test_missing_night_action_round(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.send({
            "type": "NIGHT_ACTION",
            "target": "p2"
        })

        self.assert_error(
            client,
            "INVALID_ROUND"
        )

    # ==========================================
    # RAW TCP MESSAGE VALIDATION
    # ==========================================

    def test_join_required_before_other_messages(self):

        with socket.create_connection(
            (LOCAL_HOST, self.server.port),
            timeout=5
        ) as raw_socket:

            raw_socket.sendall(
                encode_message({
                    "type": "START_GAME"
                })
            )

            with raw_socket.makefile("rb") as reader:

                response = decode_message(
                    reader.readline()
                )

            self.assertEqual(
                response["type"],
                "ERROR"
            )

            self.assertEqual(
                response["code"],
                "NOT_REGISTERED"
            )

    def test_malformed_json_rejected(self):

        with socket.create_connection(
            (LOCAL_HOST, self.server.port),
            timeout=5
        ) as raw_socket:

            raw_socket.sendall(
                b"invalid json\n"
            )

            with raw_socket.makefile("rb") as reader:

                response = decode_message(
                    reader.readline()
                )

            self.assertEqual(
                response["type"],
                "ERROR"
            )

            self.assertEqual(
                response["code"],
                "INVALID_MESSAGE"
            )

    # ==========================================
    # GAME MESSAGE DELIVERY
    # ==========================================

    def test_role_assignment_and_night_phase(self):

        players, roles = self.start_match()

        assigned = list(roles.values())

        self.assertEqual(
            assigned.count("UNSHOWERED"),
            1
        )

        self.assertEqual(
            assigned.count("SAFE_GUARD"),
            1
        )

        self.assertEqual(
            assigned.count("HYGIENE_INSPECTOR"),
            1
        )

        self.assertEqual(
            assigned.count("CIVILIAN"),
            MIN_PLAYERS - 3
        )

    def test_private_prompt_delivery(self):

        players, roles = self.start_match()

        expected_actions = {
            "UNSHOWERED": "INFECT",
            "SAFE_GUARD": "PROTECT",
            "HYGIENE_INSPECTOR": "INVESTIGATE"
        }

        # Move to discussion after all night prompts
        # have already been queued by the server.
        self.advance_phase()

        for client, player_id in players:

            prompts = []

            while True:

                try:
                    message = client.incoming_messages.get(
                        timeout=5
                    )

                except queue.Empty:
                    self.fail("Discussion phase not received.")

                if message["type"] == "PRIVATE_PROMPT":
                    prompts.append(message)

                if (
                    message["type"] == "PHASE"
                    and message["phase"] == "DISCUSSION"
                ):
                    break

            role = roles[player_id]

            if role == "CIVILIAN":

                self.assertEqual(prompts, [])

            else:

                self.assertEqual(len(prompts), 1)

                self.assertEqual(
                    prompts[0]["action"],
                    expected_actions[role]
                )

    def test_public_chat_broadcast(self):

        players, roles = self.start_match()

        self.advance_phase()

        sender, sender_id = players[0]

        sender.send({
            "type": "CHAT",
            "message": "Hello everyone!",
            "round": 1
        })

        for client, player_id in players:

            message = self.wait_for_message(
                client,
                "CHAT"
            )

            self.assertEqual(
                message["player_id"],
                sender_id
            )

            self.assertEqual(
                message["username"],
                "Player1"
            )

            self.assertEqual(
                message["message"],
                "Hello everyone!"
            )

            self.assertEqual(
                message["round"],
                1
            )

    def test_stale_chat_round_rejected(self):

        players, roles = self.start_match()

        self.advance_phase()

        client = players[0][0]

        client.send({
            "type": "CHAT",
            "message": "Outdated message",
            "round": 0
        })

        self.assert_error(
            client,
            "INVALID_ROUND"
        )

    def test_late_join_rejected(self):

        self.start_match()

        late_client = self.connect_client(
            "LatePlayer"
        )

        self.assert_error(
            late_client,
            "GAME_ALREADY_STARTED"
        )

    # ==========================================
    # DISCONNECTION AND SESSION RESET
    # ==========================================

    def test_midgame_disconnect_broadcast(self):

        players, roles = self.start_match()

        civilian_client, civilian_id = next(
            (client, player_id)
            for client, player_id in players
            if roles[player_id] == "CIVILIAN"
        )

        civilian_client.disconnect()

        observer = next(
            client
            for client, player_id in players
            if player_id != civilian_id
        )

        message = self.wait_for_message(
            observer,
            "ELIMINATED"
        )

        self.assertEqual(
            message["player_id"],
            civilian_id
        )

        self.assertEqual(
            message["reason"],
            "DISCONNECT"
        )

    def test_server_resets_when_all_players_leave(self):

        client, player_id = self.register_client(
            "Player1"
        )

        client.disconnect()

        deadline = time.monotonic() + 5

        # Wait for the server reader thread to
        # finish processing the disconnection.
        while True:

            with self.server.lock:

                if not self.server.clients:
                    break

            if time.monotonic() >= deadline:
                self.fail("Server did not clear the lobby.")

            time.sleep(0.01)

        new_client, new_id = self.register_client(
            "NewPlayer"
        )

        self.assertEqual(new_id, "p1")

        message = self.wait_for_message(
            new_client,
            "PLAYER_LIST"
        )

        self.assertEqual(message["count"], 1)
        self.assertEqual(message["host_id"], new_id)

    def test_server_shutdown_disconnects_client(self):

        client, player_id = self.register_client(
            "Player1"
        )

        self.server.shutdown()

        self.wait_for_message(
            client,
            "LOCAL_DISCONNECTED"
        )

        self.assertFalse(client.is_connected)


if __name__ == "__main__":
    unittest.main()