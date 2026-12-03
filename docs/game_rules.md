
# HELL WEEK: Who Didn't Shower?
## Game Rules and Implementation Constraints

Status: Proposed development specification.

## 1. Player Distribution

- Minimum players: 5
- Maximum players: 10
- Unshowered Student (Mafia): 1
- Safe Guard (Doctor): 1
- Hygiene Inspector (Detective): 1
- Regular Komsai Students (Civilian): 2-7

The number of regular students is equal to the total
number of players minus three.

## 2. Lobby Rules

- The first registered player becomes the host.
- Only the host can start the game.
- At least five players are required to start.
- A maximum of ten players may join.
- Usernames must be unique.
- The server assigns a unique ID to each player.
- Host privileges transfer if the host leaves the lobby.
- New players cannot join an ongoing game.

## 3. Player Roles

### Unshowered Student (Mafia)

- Belongs to the Unshowered team.
- Privately selects one living player to infect each night.
- Cannot infect themselves.
- Participates in daytime discussions and voting.
- Attempts to conceal their identity.

### Safe Guard (Doctor)

- Belongs to the Komsai Students team.
- Privately selects one living player to protect each night.
- May protect themselves.
- May protect the same player on consecutive nights.
- Prevents infection if the protected player is targeted.
- Does not know the Unshowered Student's selected target.

### Hygiene Inspector (Detective)

- Belongs to the Komsai Students team.
- Privately investigates one other living player each night.
- Receives a confidential investigation result.
- Only learns whether the target is the Unshowered Student.
- Cannot investigate themselves.
- May investigate the same player on consecutive nights.
- May share investigation findings during public discussion.

### Regular Komsai Student (Civilian)

- Belongs to the Komsai Students team.
- Participates in public discussions and voting.
- Has no special nighttime action.

## 4. Game States and Duration

| State | Default Duration |
| --- | --- |
| LOBBY | Until the host starts |
| NIGHT | 30 seconds |
| DISCUSSION | 60 seconds |
| VOTING | 30 seconds |
| GAME_OVER | Until disconnection |

Phase durations may be adjusted for testing and demonstrations.

The server controls all phase transitions and deadlines.
Client-side timers are for display purposes only.

## 5. Game Flow

1. Players connect to the server and enter the lobby.
2. The host starts the game.
3. The server randomly assigns confidential roles.
4. The night phase begins.
5. Eligible special roles submit private actions.
6. The server resolves all night actions.
7. The server checks the winning conditions.
8. If no team wins, the discussion stage begins.
9. Living players discuss and identify suspects.
10. The voting stage begins.
11. The server tallies votes and resolves elimination.
12. The server checks the winning conditions again.
13. If no team wins, another night phase begins.
14. When a team wins, all player roles are revealed.

## 6. Night Phase Rules

- Public chat and voting are disabled.
- Only living special-role players may submit actions.
- Each eligible player may submit one accepted action.
- Targets must be living players.
- Duplicate, invalid, and outdated actions are rejected.
- Missing actions are skipped when the timer expires.
- The phase may end early if all eligible players act.
- All valid night actions are resolved together before
  applying the resulting infection elimination.

### Infection and Protection

- If the Unshowered Student and Safe Guard select the
  same target, the targeted player survives.
- If the infected player is not protected, they are eliminated.
- If no infection action is submitted, nobody is infected.
- If no protection action is submitted, nobody is protected.

### Investigation

- The server checks the investigated player's assigned role.
- The result indicates whether the target is Unshowered.
- The result is sent exclusively to the Hygiene Inspector.
- Other special roles are not revealed.

### Private Communication

Each living special-role player receives a private
interaction panel for their nighttime action.

The server sends private prompts and confirmations
to the appropriate client only.

Private selections and investigation results must
never be publicly broadcast.

Only the public outcome of the night is announced
to all players.

## 7. Discussion Rules

- Only living players may send public chat messages.
- Public chat is enabled during DISCUSSION.
- Players may share suspicions and investigation findings.
- Players may conceal or misrepresent their roles.
- Voting remains disabled during discussion.

## 8. Voting Rules

- Only living players may vote.
- Each living player may submit one accepted vote.
- Players cannot vote for themselves.
- Eliminated players cannot be selected.
- The player with the highest vote count is eliminated.
- A tie for the highest vote count results in no elimination.
- If no valid votes are submitted, no player is eliminated.
- Missing votes count as abstentions.
- Voting may end early when all eligible players vote.

## 9. Eliminated Players

Eliminated players:

- May continue observing public game updates.
- Cannot send public chat messages.
- Cannot vote.
- Cannot perform nighttime actions.
- Remain eliminated for the rest of the game.

## 10. Winning Conditions

### Komsai Students Victory

The Unshowered Student has been eliminated.

### Unshowered Student Victory

The number of living Unshowered Students is equal to
or greater than the number of living opposing students.

The server checks winning conditions after night
resolution, voting resolution, and player disconnections.

## 11. Game Over

- The server announces the winning team.
- All player identities and assigned roles are revealed.
- Clients display the final game results.
- Players may disconnect from the server.
- Replay functionality is outside the initial scope.

## 12. Disconnection Rules

- Players leaving before the game starts are removed
  from the lobby.
- Players disconnecting during a game are eliminated.
- Pending actions from disconnected players are discarded.
- Pending actions targeting disconnected players are invalidated.
- The server updates the player list and checks the winner.
- Automatic reconnection is not supported.

## 13. Confidentiality and Validation

- The server maintains the authoritative game state.
- Roles remain confidential until GAME_OVER.
- Private actions are never publicly broadcast.
- Investigation results are sent only to the Inspector.
- The server validates actions using the sender's
  registered connection and assigned role.
- Clients cannot independently determine game outcomes.
- Private communication uses server-controlled message
  routing rather than encryption.

## 14. Implementation Limitations

- One active game session per server instance.
- One Unshowered Student per game.
- Five to ten players per game.
- Temporary in-memory data storage.
- No external database.
- No persistent user accounts.
- No automatic reconnection.
- Local Area Network (LAN) multiplayer.

## 15. Future Improvements

The following features are outside the initial scope:

- Multiple Unshowered Students.
- Private Mafia group chat.
- Collaborative infection target selection.
- Additional special roles.
- Replay functionality.
- Multiple game rooms.
- Additional visual customization.

Development will prioritize reliable networking and
complete core gameplay before optional features.
