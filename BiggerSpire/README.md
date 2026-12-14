# Bigger Spire

Version 2.0.8, published here on 2026-12-14. Modified from vertopolkaLF/ultimate-custom-run at 1aa91243220f66f52277cd608603abff7fb55e47 for extended Standard routes. The GPL v3 license is retained.

A local, Simplified Chinese continuation of [Ultimate Custom Run](https://github.com/vertopolkaLF/ultimate-custom-run) for Slay the Spire 2 v0.114.0.

From **Standard Mode**, open character selection and choose **Default · 3 acts**, **Long · 6 acts**, or **Epic · 9 acts** under **Adventure Length**. The last local choice is selected the next time you enter character selection as a solo player or co-op host, including after a game restart. The first three acts follow the normal lobby selection. Later rotations choose unlocked, enabled maps in their original act slots without repeats until the alternatives for that slot run out. An exhausted slot returns to its opening map. STS2 Things' guaranteed choices still apply to the opening rotation, and disabled Things acts stay out of the later pools. The same opening acts, seed, unlocks, and effective mod settings generate the same rotations. Each act keeps its own normal map and encounters.

At Ascension 0–9, each act ends after one boss fight. At Ascension 10, the first two acts have one boss each. Act 3 and every later act have two. STS2 Things' Journey retains its two selectable routes and opens the other boss after the first on eligible A10 acts. Boss health, enemy damage, player maximum HP, and the normal Ancient healing rules use the game and content mods' own values.

On new Long and Epic runs, each act uses its own eligible boss pool and prefers bosses that have yet to be scheduled on the route. When that pool is exhausted, the least recently scheduled boss comes first. Paired bosses are distinct where the pools allow it. STS2 Things' configured restrictions and Journey's separate boss pools still apply. Old saves already containing boss assignments keep those assignments as far as Bigger Spire is concerned.

On a revisit to the same map, the first three entries in its elite queue prefer encounters outside the earlier openings for that map. This rearranges the generated queue and preserves its encounter counts. Journey's railway uses its own encounter sequence. While viewing the map in a Long or Epic run, the header displays the current and total number of acts.

In extended runs, Neow's offer stays in the opening act. Later acts that would draw Neow use another Ancient, favoring those outside the rest of the planned route. If that map has no unlocked alternative, it draws from the base game's later-act Ancient pools. Already generated maps in saved runs retain their current Ancient.

In Standard co-op, the host's choice travels in the native lobby start packet. All players need matching gameplay mods and versions. The complete route is persisted by the game's normal save format. Daily, Custom, Blitz, and Dread modes keep their own start flows.

With Quick SL installed, same-seed restarts retain the selected route and new-seed restarts keep the current 3/6/9-act length while rolling a new route. Quick load continues through the saved route.

Version 2.0.0 replaces the previous custom-run editor. Backups are kept separately. A save using modifiers removed in 2.0.0 should be resumed with its archived original version.

## Build and verify

Run from the BiggerSpire directory with .NET 9 and an installed Windows copy of the game.

```powershell
$gamePath = 'C:\Games\Slay the Spire 2'
.\build.ps1 -GamePath $gamePath
dotnet run --project tests/Smoke -c Release "-p:Sts2Path=$gamePath" -- $gamePath
```

Copy the built content/UltimateCustomRun directory to the game mods directory. Restart the game after installation unless it has already started with the new DLL. The ZIP is written to `artifacts`. The original upstream license is retained in [LICENSE](LICENSE).
