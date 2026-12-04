
"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: To be assigned (Member 2)
Module: Server-side Networking

Responsible for managing client connections,
player registration, message routing,
and communication with the game logic module.

References:
- docs/protocol.md
- docs/game_rules.md
"""

import argparse
import logging
import os
import queue
import socket
import sys
import threading
import time

from protocol import (
    DEFAULT_PORT,
    SERVER_HOST,
    BUFFER_SIZE,
    MIN_PLAYERS,
    MAX_PLAYERS,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)

from game_logic import (
    Game,
    GameError,
    NIGHT,
    DISCUSSION,
    VOTING,
    NIGHT_DURATION,
    DISCUSSION_DURATION,
    VOTING_DURATION,
)

log = logging.getLogger("server")

# Seconds a new connection has to send its JOIN message.
JOIN_TIMEOUT = 10
# How often the accept loop wakes up to check for shutdown. (Needed so
# Ctrl+C works on Windows, where a blocking accept() ignores it.)
ACCEPT_TIMEOUT = 0.25
LISTEN_BACKLOG = 16
# If a client falls this many messages behind, it is dropped.
MAX_OUTBOX = 500

"""
CMSC 137 - Laboratory Exercise 6
HELL WEEK: Who Didn't Shower?

Author: To be assigned (Member 2)
Module: Server-side Networking

Responsible for managing client connections,
player registration, message routing,
and communication with the game logic module.

References:
- docs/protocol.md
- docs/game_rules.md

HOW THE PIECES FIT
------------------
* One thread accepts connections.
* One reader thread per client: recv -> MessageBuffer -> decode -> route.
* One writer thread per client, fed by an outbox queue. Game code never
  touches a socket; it just queues bytes. This keeps all socket writes
  serialized per client, and a slow client can never freeze the server
  while it holds the game lock.
* ONE lock (`GameServer.lock`) protects the Game object and the table of
  connected clients. Every handler takes it, calls game_logic, and sends
  the returned events.
* Phase timers (threading.Timer) take the same lock before touching
  the game, and ignore themselves if the phase already moved on.

WHERE EACH TODO LIVES
---------------------
 1-2  GameServer.start()              socket, bind, listen
 3    GameServer._accept_loop()       one thread per client
 4-5  GameServer._register()          registration, lobby limits, clients{}
 6-7  GameServer._dispatch()          public broadcast / private delivery
 8    GameServer._handle_message()    validation and routing
 9    game_logic.Game                 all rules
 10   GameServer.lock + ClientConnection outbox
 11   GameServer._drop_client()       disconnects and errors
 12   GameServer.shutdown()           safe shutdown

Run:  python server.py [--port 5000] [--night 30] [--discussion 60] [--voting 30]
"""

import argparse
import logging
import os
import queue
import socket
import sys
import threading
import time

from protocol import (
    DEFAULT_PORT,
    SERVER_HOST,
    BUFFER_SIZE,
    MIN_PLAYERS,
    MAX_PLAYERS,
    encode_message,
    decode_message,
    MessageBuffer,
    ProtocolError
)

from game_logic import (
    Game,
    GameError,
    NIGHT,
    DISCUSSION,
    VOTING,
    NIGHT_DURATION,
    DISCUSSION_DURATION,
    VOTING_DURATION,
)


log = logging.getLogger("server")

# Seconds a new connection has to send its JOIN message.
JOIN_TIMEOUT = 10
# How often the accept loop wakes up to check for shutdown. (Needed so
# Ctrl+C works on Windows, where a blocking accept() ignores it.)
ACCEPT_TIMEOUT = 0.25
LISTEN_BACKLOG = 16
# If a client falls this many messages behind, it is dropped.
MAX_OUTBOX = 500


def make_error(code, message):
    return {"type": "ERROR", "code": code, "message": message}


def get_local_ip():
    """Best-effort LAN address, shown so players know what to type."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # No packet is actually sent for a UDP connect().
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        finally:
            probe.close()
    except OSError:
        return "127.0.0.1"


# ==================================================
# CLIENT CONNECTION (socket + outbox + writer thread)
# ==================================================

class ClientConnection:
    """
    One connected client.

    send() only queues bytes; a dedicated writer thread performs the
    actual sendall(), so socket writes for a client are never
    interleaved and never block the game lock.
    """

    def __init__(self, sock, addr):
        self.sock = sock
        self.addr = addr
        self.player_id = None   # set after successful registration

        self.outbox = queue.Queue(maxsize=MAX_OUTBOX)
        self._state_lock = threading.Lock()
        self._closing = False
        self._closed = False

        self.writer = threading.Thread(target=self._write_loop, daemon=True)
        self.writer.start()

    @property
    def label(self):
        return f"{self.addr[0]}:{self.addr[1]}"

    def send(self, message):
        """Queue a message dict. Returns False if it could not be queued."""
        with self._state_lock:
            if self._closing or self._closed:
                return False

        try:
            data = encode_message(message)
        except ProtocolError as error:
            log.error("Could not encode %s: %s", message.get("type"), error)
            return False

        try:
            self.outbox.put_nowait(data)
            return True
        except queue.Full:
            log.warning("%s is too slow; dropping connection.", self.label)
            self.force_close()
            return False

    def close_after_flush(self):
        """Send everything already queued, then close the socket."""
        with self._state_lock:
            if self._closing:
                return
            self._closing = True
        try:
            self.outbox.put_nowait(None)
        except queue.Full:
            self.force_close()

    def force_close(self):
        """Close immediately (unsent messages are discarded)."""
        with self._state_lock:
            self._closing = True
        self._close_socket()
        try:
            self.outbox.put_nowait(None)   # wake the writer so it exits
        except queue.Full:
            pass

    def join(self, timeout):
        self.writer.join(timeout)

    def _write_loop(self):
        try:
            while True:
                data = self.outbox.get()
                if data is None:
                    break
                self.sock.sendall(data)
        except OSError:
            pass
        finally:
            self._close_socket()

    def _close_socket(self):
        with self._state_lock:
            if self._closed:
                return
            self._closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)   # unblocks recv()
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


# ==================================================
# GAME SERVER
# ==================================================

class GameServer:

    def __init__(self, host=SERVER_HOST, port=DEFAULT_PORT, durations=None):
        self.host = host
        self.port = port
        self.durations = dict(durations or {})

        # Protects self.game, self.clients and the phase timer.
        self.lock = threading.RLock()

        self.game = Game(**self.durations)
        self.clients = {}          # player_id -> ClientConnection
        self.connections = set()   # every open connection (incl. unregistered)

        self.server_socket = None
        self.running = threading.Event()
        self._accept_thread = None

        self._timer = None
        self._timer_phase_id = -1

    # --------------------------------------------------
    # TODO 1, 2 - create, bind, listen
    # --------------------------------------------------

    def start(self):
        """Bind, listen, and accept clients in a background thread."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        # On Windows SO_REUSEADDR lets a second server steal the port,
        # so only use it on other systems.
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            sock.bind((self.host, self.port))
            sock.listen(LISTEN_BACKLOG)
        except OSError:
            sock.close()
            raise

        sock.settimeout(ACCEPT_TIMEOUT)
        self.server_socket = sock
        self.port = sock.getsockname()[1]   # resolves port 0 for tests

        self.running.set()
        self._accept_thread = threading.Thread(
            target=self._accept_loop, daemon=True
        )
        self._accept_thread.start()
        log.info("Listening on %s:%d", self.host, self.port)

    # --------------------------------------------------
    # TODO 3 - accept clients, one thread each
    # --------------------------------------------------

    def _accept_loop(self):
        while self.running.is_set():
            try:
                client_socket, addr = self.server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break   # listening socket was closed

            threading.Thread(
                target=self._handle_client,
                args=(client_socket, addr),
                daemon=True,
            ).start()

    def _handle_client(self, client_socket, addr):
        """Reader thread for one client (lives as long as the connection)."""
        conn = ClientConnection(client_socket, addr)
        with self.lock:
            self.connections.add(conn)
        log.info("Connection from %s", conn.label)

        try:
            client_socket.settimeout(JOIN_TIMEOUT)
            client_socket.setsockopt(
                socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1
            )
            self._receive_loop(conn)
        except Exception:
            log.exception("Unexpected error with %s", conn.label)
        finally:
            self._drop_client(conn)

    def _receive_loop(self, conn):
        # Every connection needs its own MessageBuffer (see protocol.py).
        buffer = MessageBuffer()

        while self.running.is_set():
            try:
                data = conn.sock.recv(BUFFER_SIZE)
            except socket.timeout:
                # Only possible before registration (timeout is cleared
                # after JOIN succeeds).
                conn.send(make_error(
                    "JOIN_TIMEOUT", "No JOIN message received in time."
                ))
                return
            except OSError:
                return

            if not data:
                return   # client closed the connection

            try:
                raw_messages = buffer.feed(data)
            except ProtocolError as error:
                # The byte stream can no longer be trusted.
                conn.send(make_error("INVALID_MESSAGE", str(error)))
                return

            for raw in raw_messages:
                try:
                    message = decode_message(raw)
                except ProtocolError as error:
                    conn.send(make_error("INVALID_MESSAGE", str(error)))
                    if conn.player_id is None:
                        return
                    continue   # one bad message does not end the session

                if not self._handle_message(conn, message):
                    return

    # --------------------------------------------------
    # TODO 4, 5 - registration and lobby limits
    # --------------------------------------------------

    def _register(self, conn, message):
        """Handle JOIN. Returns False if the connection must be closed."""
        with self.lock:
            try:
                player, events = self.game.add_player(
                    message.get("username")
                )
            except GameError as error:
                conn.send(make_error(error.code, error.message))
                log.info("Rejected %s: %s", conn.label, error.code)
                return False

            conn.player_id = player.player_id
            self.clients[player.player_id] = conn
            log.info("%s registered as '%s' (id %d)",
                     conn.label, player.username, player.player_id)
            self._dispatch(events)

        conn.sock.settimeout(None)   # registered: wait for data indefinitely
        return True

    # --------------------------------------------------
    # TODO 8 - validate and route incoming messages
    # --------------------------------------------------

    def _handle_message(self, conn, message):
        """Route one decoded message. Returns False to end the session."""
        message_type = message["type"]

        if conn.player_id is None:
            if message_type != "JOIN":
                conn.send(make_error(
                    "NOT_REGISTERED", "Send a JOIN message first."
                ))
                return False
            return self._register(conn, message)

        if message_type == "DISCONNECT":
            return False

        with self.lock:
            player_id = conn.player_id

            # The connection may have been dropped while we waited.
            if self.clients.get(player_id) is not conn:
                return False

            try:
                events = self._route_to_game(player_id, message_type, message)
            except GameError as error:
                conn.send(make_error(error.code, error.message))
                return True
            except Exception:
                log.exception("Error while handling %s", message_type)
                conn.send(make_error(
                    "INTERNAL_ERROR", "The server could not process that."
                ))
                return True

            self._dispatch(events)
            self._sync_timer()
        return True

    def _route_to_game(self, player_id, message_type, message):
        # TODO 9 - the identity always comes from the registered
        # connection (player_id), never from anything in the message.
        game = self.game

        if message_type == "START_GAME":
            log.info("Player %d requested START_GAME", player_id)
            return game.start_game(player_id)

        if message_type == "CHAT":
            text = message.get("message", message.get("text"))
            return game.handle_chat(player_id, text)

        if message_type == "VOTE":
            return game.submit_vote(player_id, message.get("target"))

        if message_type == "NIGHT_ACTION":
            return game.submit_night_action(
                player_id,
                message.get("target"),
                action=message.get("action"),
                round_number=message.get("round"),
            )

        if message_type == "JOIN":
            raise GameError("ALREADY_JOINED", "You are already registered.")

        raise GameError(
            "UNKNOWN_TYPE", f"Unsupported message type: {message_type}"
        )

    # --------------------------------------------------
    # TODO 6, 7 - public broadcast and private delivery
    # --------------------------------------------------

    def _dispatch(self, events):
        """
        Deliver (recipient, message) events from game_logic.

        recipient None -> everyone connected (public)
        recipient int  -> only that player's connection (private)
        """
        with self.lock:
            for recipient, message in events:
                if recipient is None:
                    for conn in list(self.clients.values()):
                        conn.send(message)
                else:
                    conn = self.clients.get(recipient)
                    if conn is not None:
                        conn.send(message)

    # --------------------------------------------------
    # Phase timers (server-controlled)
    # --------------------------------------------------

    def _cancel_timer(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _sync_timer(self):
        """Start a timer whenever the game has entered a new phase."""
        with self.lock:
            game = self.game
            if game.phase_id == self._timer_phase_id:
                return

            self._cancel_timer()
            self._timer_phase_id = game.phase_id

            duration = game.phase_duration()
            if game.phase in (NIGHT, DISCUSSION, VOTING) and duration > 0:
                self._timer = threading.Timer(
                    duration, self._on_phase_timeout, args=(game.phase_id,)
                )
                self._timer.daemon = True
                self._timer.start()

    def _on_phase_timeout(self, phase_id):
        with self.lock:
            # Ignore a timer that fired just as the phase ended early.
            if not self.running.is_set() or self.game.phase_id != phase_id:
                return
            try:
                events = self.game.on_timeout()
            except Exception:
                log.exception("Error while handling phase timeout")
                return
            self._dispatch(events)
            self._sync_timer()

    # --------------------------------------------------
    # TODO 11 - disconnections and errors
    # --------------------------------------------------

    def _drop_client(self, conn):
        """Clean up a connection. Safe to call more than once."""
        with self.lock:
            self.connections.discard(conn)
            player_id = conn.player_id

            if player_id is not None and self.clients.get(player_id) is conn:
                del self.clients[player_id]
                log.info("Player %d disconnected", player_id)
                try:
                    events = self.game.remove_player(player_id)
                except Exception:
                    log.exception("Error while removing player")
                    events = []
                self._dispatch(events)

                if not self.clients:
                    self._reset_game()
                else:
                    self._sync_timer()

        conn.close_after_flush()

    def _reset_game(self):
        """Everyone left: go back to a fresh lobby."""
        with self.lock:
            self._cancel_timer()
            self._timer_phase_id = -1
            self.game = Game(**self.durations)
            log.info("All players left. Lobby reset.")

    # --------------------------------------------------
    # TODO 12 - safe shutdown
    # --------------------------------------------------

    def shutdown(self):
        """Stop accepting, notify clients, close everything."""
        if not self.running.is_set() and self.server_socket is None:
            return

        self.running.clear()

        if self.server_socket is not None:
            try:
                self.server_socket.close()
            except OSError:
                pass
            self.server_socket = None

        with self.lock:
            self._cancel_timer()
            connections = list(self.connections)
            for conn in connections:
                conn.send({
                    "type": "ANNOUNCEMENT",
                    "message": "The server is shutting down.",
                    "server_shutdown": True,
                })
                conn.close_after_flush()

        for conn in connections:
            conn.join(timeout=2)   # let queued messages flush

        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2)
        log.info("Server stopped.")


# ==================================================
# COMMAND LINE ENTRY POINT
# ==================================================

def parse_args():
    parser = argparse.ArgumentParser(description="HELL WEEK game server")
    parser.add_argument("--host", default=SERVER_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--night", type=float, default=NIGHT_DURATION,
                        help="night phase seconds")
    parser.add_argument("--discussion", type=float,
                        default=DISCUSSION_DURATION,
                        help="discussion stage seconds")
    parser.add_argument("--voting", type=float, default=VOTING_DURATION,
                        help="voting stage seconds")
    return parser.parse_args()


def main():
    """Main entry point of the game server."""

    args = parse_args()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    print("HELL WEEK: Who Didn't Shower?")

    server = GameServer(
        args.host,
        args.port,
        durations={
            "night_duration": args.night,
            "discussion_duration": args.discussion,
            "voting_duration": args.voting,
        },
    )

    try:
        server.start()
    except OSError as error:
        print(f"Could not start the server on port {args.port}: {error}")
        return 1

    print(f"Players ({MIN_PLAYERS}-{MAX_PLAYERS}) connect to "
          f"{get_local_ip()}:{server.port}")
    print("Press Ctrl+C to stop.")

    try:
        while server.running.is_set():
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())