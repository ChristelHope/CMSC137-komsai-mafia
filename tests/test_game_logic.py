"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: Ong, Christel Hope
Module: Automated Game Logic Testing

Tests the server-side game rules independently
of TCP networking and the graphical interface.
"""

import unittest
import random

from game_logic import (
    Game,
    GameError,
    LOBBY,
    NIGHT,
    DISCUSSION,
    VOTING,
    GAME_OVER,
    UNSHOWERED,
    SAFE_GUARD,
    HYGIENE_INSPECTOR,
    CIVILIAN,
    TEAM_STUDENTS,
    TEAM_UNSHOWERED
)

from protocol import MIN_PLAYERS, MAX_PLAYERS


class TestGameLogic(unittest.TestCase):

    # ==========================================
    # TEST SETUP AND HELPER METHODS
    # ==========================================

    def setUp(self):
        self.game = Game(rng=random.Random(42))

    def add_players(self, count=MIN_PLAYERS):
        """Register a specified number of players."""

        players = []

        for i in range(count):
            player, events = self.game.add_player(
                f"Player{i + 1}"
            )
            players.append(player)

        return players

    def start_match(self, count=MIN_PLAYERS):
        """Create a lobby and start a match."""

        players = self.add_players(count)
        events = self.game.start_game(
            players[0].player_id
        )

        return players, events

    def get_role(self, role):
        """Find the player assigned a specific role."""

        return next(
            player
            for player in self.game.players.values()
            if player.role == role
        )

    def advance_to_voting(self):
        """Advance phases without waiting for timers."""

        self.game.on_timeout()
        self.game.on_timeout()

        self.assertEqual(self.game.phase, VOTING)

    def assert_game_error(self, code, function, *args):
        """Verify that an invalid request is rejected."""

        with self.assertRaises(GameError) as context:
            function(*args)

        self.assertEqual(context.exception.code, code)

    # ==========================================
    # LOBBY AND PLAYER REGISTRATION
    # ==========================================

    def test_initial_game_state(self):
        self.assertEqual(self.game.phase, LOBBY)
        self.assertEqual(self.game.round, 0)
        self.assertEqual(len(self.game.players), 0)
        self.assertIsNone(self.game.winner)

    def test_player_registration(self):
        player, events = self.game.add_player("Player1")

        self.assertEqual(player.player_id, "p1")
        self.assertEqual(player.username, "Player1")
        self.assertTrue(player.connected)
        self.assertTrue(player.alive)

        self.assertIn(
            (
                "p1",
                {
                    "type": "WELCOME",
                    "player_id": "p1"
                }
            ),
            events
        )

    def test_first_player_is_host(self):
        players = self.add_players(2)

        self.assertTrue(players[0].is_host)
        self.assertFalse(players[1].is_host)

    def test_duplicate_username(self):
        self.game.add_player("Player1")

        self.assert_game_error(
            "USERNAME_TAKEN",
            self.game.add_player,
            "player1"
        )

    def test_invalid_username(self):
        for username in ["", "   ", None, "A" * 21]:
            with self.subTest(username=username):
                self.assert_game_error(
                    "INVALID_USERNAME",
                    self.game.add_player,
                    username
                )

    def test_maximum_players(self):
        self.add_players(MAX_PLAYERS)

        self.assert_game_error(
            "LOBBY_FULL",
            self.game.add_player,
            "ExtraPlayer"
        )

    def test_host_transfer(self):
        players = self.add_players(3)

        self.game.remove_player(players[0].player_id)

        self.assertTrue(players[1].is_host)
        self.assertNotIn(
            players[0].player_id,
            self.game.players
        )

    def test_minimum_players_required(self):
        players = self.add_players(MIN_PLAYERS - 1)

        self.assert_game_error(
            "NOT_ENOUGH_PLAYERS",
            self.game.start_game,
            players[0].player_id
        )

    def test_only_host_can_start(self):
        players = self.add_players()

        self.assert_game_error(
            "NOT_HOST",
            self.game.start_game,
            players[1].player_id
        )

    def test_no_join_after_game_start(self):
        self.start_match()

        self.assert_game_error(
            "GAME_ALREADY_STARTED",
            self.game.add_player,
            "LatePlayer"
        )

    def test_player_joining_after_game_over_waits_for_host_restart(self):
        players, _ = self.start_match()
        self.game._end_game(TEAM_STUDENTS)

        newcomer, events = self.game.add_player("LatePlayer")

        newcomer_messages = [
            message
            for recipient, message in events
            if recipient == newcomer.player_id
        ]
        phase = next(
            message for message in newcomer_messages
            if message["type"] == "PHASE"
        )
        results = next(
            message for message in newcomer_messages
            if message["type"] == "GAME_OVER"
        )
        restart_status = next(
            message for recipient, message in events
            if message["type"] == "RESTART_STATUS"
        )

        self.assertEqual(self.game.phase, GAME_OVER)
        self.assertEqual(phase["phase"], GAME_OVER)
        self.assertEqual(
            {player["id"] for player in results["players"]},
            {player.player_id for player in players},
        )
        self.assertIn(newcomer.player_id, self.game.restart_ready)
        self.assertIn(newcomer.player_id, restart_status["ready_player_ids"])

    # ==========================================
    # ROLE ASSIGNMENT AND CONFIDENTIALITY
    # ==========================================

    def test_role_distribution(self):
        players, events = self.start_match()

        roles = [player.role for player in players]

        self.assertEqual(roles.count(UNSHOWERED), 1)
        self.assertEqual(roles.count(SAFE_GUARD), 1)
        self.assertEqual(roles.count(HYGIENE_INSPECTOR), 1)
        self.assertEqual(
            roles.count(CIVILIAN),
            MIN_PLAYERS - 3
        )

    def test_private_role_assignment(self):
        players, events = self.start_match()

        role_events = [
            (recipient, message)
            for recipient, message in events
            if message["type"] == "ROLE"
        ]

        self.assertEqual(len(role_events), MIN_PLAYERS)

        for recipient, message in role_events:
            self.assertIsNotNone(recipient)

            self.assertEqual(
                message["role"],
                self.game.players[recipient].role
            )

    def test_public_player_list_hides_roles(self):
        self.start_match()

        message = self.game._player_list_message()

        for player in message["players"]:
            self.assertNotIn("role", player)

    def test_game_starts_at_night(self):
        self.start_match()

        self.assertEqual(self.game.phase, NIGHT)
        self.assertEqual(self.game.round, 1)

    # ==========================================
    # NIGHT ACTIONS
    # ==========================================

    def test_private_night_prompts(self):
        players, events = self.start_match()

        prompts = [
            (recipient, message)
            for recipient, message in events
            if message["type"] == "PRIVATE_PROMPT"
        ]

        self.assertEqual(len(prompts), 3)

        for recipient, message in prompts:
            player = self.game.players[recipient]

            self.assertNotEqual(player.role, CIVILIAN)

            if player.role == SAFE_GUARD:
                self.assertIn(
                    recipient,
                    message["targets"]
                )
            else:
                self.assertNotIn(
                    recipient,
                    message["targets"]
                )

    def test_civilian_cannot_perform_night_action(self):
        self.start_match()

        civilian = self.get_role(CIVILIAN)
        target = self.get_role(UNSHOWERED)

        self.assert_game_error(
            "UNAUTHORIZED",
            self.game.submit_night_action,
            civilian.player_id,
            target.player_id,
            self.game.round
        )

    def test_invalid_night_round(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        target = self.get_role(CIVILIAN)

        self.assert_game_error(
            "INVALID_ROUND",
            self.game.submit_night_action,
            attacker.player_id,
            target.player_id,
            self.game.round + 1
        )

    def test_duplicate_night_action(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        target = self.get_role(CIVILIAN)

        self.game.submit_night_action(
            attacker.player_id,
            target.player_id,
            self.game.round
        )

        self.assert_game_error(
            "DUPLICATE_ACTION",
            self.game.submit_night_action,
            attacker.player_id,
            target.player_id,
            self.game.round
        )

    def test_invalid_night_target(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)

        self.assert_game_error(
            "INVALID_TARGET",
            self.game.submit_night_action,
            attacker.player_id,
            "nonexistent",
            self.game.round
        )

    def test_unshowered_cannot_target_self(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)

        self.assert_game_error(
            "INVALID_TARGET",
            self.game.submit_night_action,
            attacker.player_id,
            attacker.player_id,
            self.game.round
        )

    def test_successful_infection(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        target = self.get_role(CIVILIAN)

        self.game.submit_night_action(
            attacker.player_id,
            target.player_id,
            self.game.round
        )

        self.game.on_timeout()

        self.assertFalse(target.alive)
        self.assertEqual(
            target.elimination_reason,
            "INFECTION"
        )
        self.assertEqual(self.game.phase, DISCUSSION)

    def test_successful_protection(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        guard = self.get_role(SAFE_GUARD)
        target = self.get_role(CIVILIAN)

        self.game.submit_night_action(
            attacker.player_id,
            target.player_id,
            self.game.round
        )

        self.game.submit_night_action(
            guard.player_id,
            target.player_id,
            self.game.round
        )

        self.game.on_timeout()

        self.assertTrue(target.alive)

    def test_guard_can_protect_self(self):
        self.start_match()

        guard = self.get_role(SAFE_GUARD)

        self.game.submit_night_action(
            guard.player_id,
            guard.player_id,
            self.game.round
        )

        self.assertEqual(
            self.game.night_submissions[guard.player_id],
            guard.player_id
        )

    def test_private_investigation_result(self):
        self.start_match()

        inspector = self.get_role(HYGIENE_INSPECTOR)
        attacker = self.get_role(UNSHOWERED)

        events = self.game.submit_night_action(
            inspector.player_id,
            attacker.player_id,
            self.game.round
        )

        events += self.game.on_timeout()

        results = [
            (recipient, message)
            for recipient, message in events
            if message["type"] == "INVESTIGATION_RESULT"
        ]

        self.assertEqual(len(results), 1)

        recipient, message = results[0]

        self.assertEqual(recipient, inspector.player_id)
        self.assertEqual(message["target"], attacker.player_id)
        self.assertTrue(message["is_unshowered"])

    def test_night_ends_when_all_actions_submitted(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        guard = self.get_role(SAFE_GUARD)
        inspector = self.get_role(HYGIENE_INSPECTOR)
        target = self.get_role(CIVILIAN)

        for actor, selected in [
            (attacker, target),
            (guard, target),
            (inspector, attacker)
        ]:
            self.game.submit_night_action(
                actor.player_id,
                selected.player_id,
                self.game.round
            )

        self.assertEqual(self.game.phase, DISCUSSION)
        self.assertTrue(target.alive)

    # ==========================================
    # DISCUSSION AND PUBLIC CHAT
    # ==========================================

    def test_public_chat(self):
        players, events = self.start_match()

        self.game.on_timeout()

        events = self.game.handle_chat(
            players[0].player_id,
            "Hello everyone!",
            self.game.round
        )

        self.assertEqual(
            events,
            [
                (
                    None,
                    {
                        "type": "CHAT",
                        "player_id": players[0].player_id,
                        "username": players[0].username,
                        "message": "Hello everyone!",
                        "round": self.game.round
                    }
                )
            ]
        )

    def test_chat_rejected_during_night(self):
        players, events = self.start_match()

        self.assert_game_error(
            "INVALID_PHASE",
            self.game.handle_chat,
            players[0].player_id,
            "Hello!",
            self.game.round
        )

    def test_invalid_chat_round(self):
        players, events = self.start_match()

        self.game.on_timeout()

        self.assert_game_error(
            "INVALID_ROUND",
            self.game.handle_chat,
            players[0].player_id,
            "Hello!",
            self.game.round + 1
        )

    # ==========================================
    # VOTING
    # ==========================================

    def test_vote_acknowledgment(self):
        players, events = self.start_match()

        self.advance_to_voting()

        events = self.game.submit_vote(
            players[0].player_id,
            players[1].player_id,
            self.game.round
        )

        self.assertIn(
            (
                players[0].player_id,
                {
                    "type": "ACTION_ACK",
                    "action": "VOTE",
                    "round": self.game.round
                }
            ),
            events
        )

    def test_duplicate_vote(self):
        players, events = self.start_match()

        self.advance_to_voting()

        self.game.submit_vote(
            players[0].player_id,
            players[1].player_id,
            self.game.round
        )

        self.assert_game_error(
            "DUPLICATE_VOTE",
            self.game.submit_vote,
            players[0].player_id,
            players[1].player_id,
            self.game.round
        )

    def test_self_vote_rejected(self):
        players, events = self.start_match()

        self.advance_to_voting()

        self.assert_game_error(
            "INVALID_TARGET",
            self.game.submit_vote,
            players[0].player_id,
            players[0].player_id,
            self.game.round
        )

    def test_invalid_vote_round(self):
        players, events = self.start_match()

        self.advance_to_voting()

        self.assert_game_error(
            "INVALID_ROUND",
            self.game.submit_vote,
            players[0].player_id,
            players[1].player_id,
            self.game.round + 1
        )

    def test_tied_vote(self):
        players, events = self.start_match()

        self.advance_to_voting()

        self.game.submit_vote(
            players[0].player_id,
            players[1].player_id,
            self.game.round
        )

        self.game.submit_vote(
            players[1].player_id,
            players[0].player_id,
            self.game.round
        )

        self.game.on_timeout()

        self.assertTrue(
            all(player.alive for player in players)
        )
        self.assertEqual(self.game.phase, NIGHT)
        self.assertEqual(self.game.round, 2)

    def test_no_votes_cast(self):
        players, events = self.start_match()

        self.advance_to_voting()
        self.game.on_timeout()

        self.assertTrue(
            all(player.alive for player in players)
        )
        self.assertEqual(self.game.round, 2)

    # ==========================================
    # WINNING CONDITIONS
    # ==========================================

    def test_students_win(self):
        players, events = self.start_match()

        attacker = self.get_role(UNSHOWERED)

        self.advance_to_voting()

        for player in players:
            if player != attacker:
                self.game.submit_vote(
                    player.player_id,
                    attacker.player_id,
                    self.game.round
                )

        self.game.on_timeout()

        self.assertFalse(attacker.alive)
        self.assertEqual(self.game.phase, GAME_OVER)
        self.assertEqual(self.game.winner, TEAM_STUDENTS)

    def test_unshowered_wins(self):
        players, events = self.start_match()

        attacker = self.get_role(UNSHOWERED)

        opponents = [
            player for player in players
            if player != attacker
        ]

        for player in opponents[:-1]:
            self.game.remove_player(player.player_id)

        self.assertEqual(self.game.phase, GAME_OVER)
        self.assertEqual(
            self.game.winner,
            TEAM_UNSHOWERED
        )

    def test_game_over_reveals_roles(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)

        events = self.game.remove_player(
            attacker.player_id
        )

        results = [
            message
            for recipient, message in events
            if message["type"] == "GAME_OVER"
        ]

        self.assertEqual(len(results), 1)
        self.assertEqual(
            results[0]["winner"],
            TEAM_STUDENTS
        )

        for player in results[0]["players"]:
            self.assertIn("role", player)

    # ==========================================
    # DISCONNECTION HANDLING
    # ==========================================

    def test_midgame_disconnection(self):
        self.start_match()

        civilian = self.get_role(CIVILIAN)

        self.game.remove_player(civilian.player_id)

        self.assertFalse(civilian.connected)
        self.assertFalse(civilian.alive)
        self.assertEqual(
            civilian.elimination_reason,
            "DISCONNECT"
        )

    def test_connected_player_count(self):
        self.start_match()

        civilian = self.get_role(CIVILIAN)

        self.game.remove_player(civilian.player_id)

        message = self.game._player_list_message()

        self.assertEqual(
            message["count"],
            MIN_PLAYERS - 1
        )

    def test_disconnected_target_action_removed(self):
        self.start_match()

        attacker = self.get_role(UNSHOWERED)
        target = self.get_role(CIVILIAN)

        self.game.submit_night_action(
            attacker.player_id,
            target.player_id,
            self.game.round
        )

        self.game.remove_player(target.player_id)

        self.assertNotIn(
            attacker.player_id,
            self.game.night_submissions
        )

    def test_eliminated_player_cannot_chat(self):
        self.start_match()

        civilian = self.get_role(CIVILIAN)

        self.game.remove_player(civilian.player_id)
        self.game.on_timeout()

        self.assert_game_error(
            "PLAYER_ELIMINATED",
            self.game.handle_chat,
            civilian.player_id,
            "I am still here!",
            self.game.round
        )


if __name__ == "__main__":
    unittest.main()