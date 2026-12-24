# Mute from the deck (#195)

## Intent
Sounds can only be silenced by editing `[notify]` in `projects.toml`. The user wants a quick
mute and unmute from the deck that gives back exactly what each theme was set to.

## Goals
- `M` in the deck toggles a mute for every cardak sound.
- Unmuting restores each theme's setting (`random`, a name, `off`) untouched.
- The mute reaches the hook's ping and the daemon's alerts, and survives restarts.
- The deck shows that sound is muted.

## Non-goals
- A screen for choosing each theme's sound (a possible follow-up).
- Muting desktop notifications: `[notify] desktop` stays what decides those.
- Anything on the phone page.

## Approaches
1. **A new key, `[notify] muted = true`, written by the deck (picked).** The hook reads the
   config on every ping and the daemon re-reads it when it changes, so one write silences all
   three programs with no restart. The theme keys are never edited, so unmute is removing the key.
2. Rewrite the theme keys to `"off"` and remember the old values somewhere. Needs a second
   place for the old values and loses them if that place is lost.
3. A mute held in the deck's memory. The hook and the daemon are other processes and make the
   sound; it would silence nothing.

## Design
- `NotifySettings.muted: bool = False`, from `[notify] muted` (must be true or false).
- `alerts._play` plays nothing when `muted`, before reading any pack. `theme_sound` and
  `alerts.check` are unchanged: a misnamed sound still warns while muted.
- `config.set_muted(path, muted)`: tomlkit edit in place. Muting sets the key (adding
  `[notify]` when missing); unmuting removes the key and writes nothing when it isn't there.
- `LiveSource.toggle_muted()` flips the key from the file as it is, under its lock, and returns the new state; `DeckSnapshot.muted` carries
  the state.
- Deck: `M` ("Mute", a deck-only action) asks the source to toggle (a failed poll's snapshot doesn't know the state), notifies
  "Sounds muted" / "Sounds on", and refreshes. A config that doesn't read: an error notice,
  nothing written. The top bar's left part ends with ` · muted` (yellow) while muted.
- The footer label stays "Mute" in both states (my call: Textual's bindings have fixed
  labels; the top bar and the notice carry the state).

## Left to the builder
Wording of notices, test layout.
