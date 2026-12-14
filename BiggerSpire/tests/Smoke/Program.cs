
using System.Runtime.CompilerServices;
using System.Runtime.Loader;
using HarmonyLib;
using MegaCrit.Sts2.Core.Combat;
using MegaCrit.Sts2.Core.Entities.Creatures;
using MegaCrit.Sts2.Core.Entities.Players;
using MegaCrit.Sts2.Core.Map;
using MegaCrit.Sts2.Core.Models;
using MegaCrit.Sts2.Core.Models.Acts;
using MegaCrit.Sts2.Core.Models.Encounters;
using MegaCrit.Sts2.Core.Models.Events;
using MegaCrit.Sts2.Core.Models.Relics;
using MegaCrit.Sts2.Core.Multiplayer.Messages.Lobby;
using MegaCrit.Sts2.Core.Multiplayer.Serialization;
using MegaCrit.Sts2.Core.Rooms;
using MegaCrit.Sts2.Core.Runs;
using MegaCrit.Sts2.Core.Saves.Runs;
using MegaCrit.Sts2.Core.TestSupport;
using MegaCrit.Sts2.Core.Timeline;
using MegaCrit.Sts2.Core.Timeline.Epochs;
using MegaCrit.Sts2.Core.Unlocks;
using UltimateCustomRun;

var data = Path.Combine(args.FirstOrDefault() ?? @"C:\Program Files (x86)\Steam\steamapps\common\Slay the Spire 2",
    "data_sts2_windows_x86_64");
AssemblyLoadContext.Default.Resolving += (_, name) =>
{
    var path = Path.Combine(data, name.Name + ".dll");
    return File.Exists(path) ? AssemblyLoadContext.Default.LoadFromAssemblyPath(path) : null;
};
Run();

[MethodImpl(MethodImplOptions.NoInlining)]
static void Run()
{
    TestMode.IsOn = true;
    ModEntry.ApplyPatches();
    ModelDb.Init([typeof(RunLengthSelection), typeof(Overgrowth), typeof(Underdocks), typeof(Hive), typeof(Glory),
        typeof(VantomBoss), typeof(CeremonialBeastBoss), typeof(TheKinBoss), typeof(Neow),
        typeof(ByrdonisElite), typeof(EntomancerElite), typeof(PhrogParasiteElite), typeof(KnightsElite),
        typeof(TerrorEelElite), typeof(SoulNexusElite),
        typeof(Orobas), typeof(Pael), typeof(Tezcatara), typeof(Nonupeipe), typeof(Tanx), typeof(Vakuu), typeof(FurCoat)]);
    InitializePacketIds();
    ModelDb.InitIds();
    AccessTools.Field(typeof(ModelDb), "_allEncounters").SetValue(null, ModelDb.All.OfType<EncounterModel>().ToArray());

    ActModel[] firstCycle = [ModelDb.Act<Overgrowth>(), ModelDb.Act<Hive>(), ModelDb.Act<Glory>()];
    ActModel[] altCycle = [ModelDb.Act<Underdocks>(), firstCycle[1], firstCycle[2]];
    var pools = ModelDb.ActsByIndex;
    var unlocks = new UnlockState([EpochModel.GetId<UnderdocksEpoch>()], [], 0);

    foreach (var count in new[] { ActRotation.Default, ActRotation.Long, ActRotation.Epic })
    {
        var acts = firstCycle.ToList();
        ActRotation.Extend(acts, count, pools, unlocks, 42);
        Check(acts.Count == count && acts.Take(3).SequenceEqual(firstCycle) &&
            acts.Select(act => act.Index).SequenceEqual(Enumerable.Range(0, count).Select(index => index % 3)),
            $"{count} acts preserve the first trio and follow the 1/2/3 rotation");
        Check(count == 3 || acts[3] == altCycle[0], "Alternative act from the native slot is eligible");
        Check(count < 9 || acts.Skip(6).SequenceEqual(firstCycle), "Exhausted slots return to their original map");

        var fresh = acts.Select(act => act.ToMutable()).ToArray();
        Check(fresh.Distinct(ReferenceEqualityComparer.Instance).Count() == count, "Each act has independent runtime state");
        foreach (var act in fresh)
            act.SetRooms(new RoomSet { Boss = ModelDb.Encounter<VantomBoss>(), Ancient = ModelDb.Event<Neow>() });

        var restored = fresh.Select(act => ActModel.FromSave(PacketRoundTrip(act.ToSave()))).ToArray();
        Check(restored.Select(act => act.Id).SequenceEqual(fresh.Select(act => act.Id)),
            $"{count}-act rotation round-trips with native act serialization");

        var run = (RunState)RuntimeHelpers.GetUninitializedObject(typeof(RunState));
        AccessTools.Field(typeof(RunState), "<Acts>k__BackingField").SetValue(run, restored);
        AccessTools.Field(typeof(RunState), "_players").SetValue(run, new List<Player>());
        AccessTools.Field(typeof(RunState), "<Rng>k__BackingField").SetValue(run, new RunRngSet("ACT_ROTATION"));
        AccessTools.Field(typeof(RunState), "<GameMode>k__BackingField").SetValue(run, GameMode.Standard);
        var sameSeedRestart = QuickRestartCompatibility.BuildRoute(run, firstCycle.ToList(), "ACT_ROTATION", unlocks);
        var newSeedRestart = QuickRestartCompatibility.BuildRoute(run, altCycle.ToList(), "NEW_SEED", unlocks);
        Check(sameSeedRestart.SequenceEqual(acts), $"Same-seed quick restart keeps the {count}-act canonical route");
        Check(newSeedRestart.Count == count && newSeedRestart.Take(3).SequenceEqual(altCycle) &&
            (count == 3 || newSeedRestart[3] == firstCycle[0]),
            $"New-seed quick restart keeps the {count}-act length and uses the new opening maps");
        var manager = RunManager.Instance;
        AccessTools.Field(typeof(RunManager), "<State>k__BackingField").SetValue(manager, run);
        var createRoom = AccessTools.Method(typeof(RunManager), "CreateRoom");
        for (var index = 0; index < count; index++)
        {
            AccessTools.Field(typeof(RunState), "_currentActIndex").SetValue(run, index);
            Check(VanillaActIndex.ForCurrentAct(run) == index % 3, $"Act {index + 1} uses its native act slot");
            Check(createRoom.Invoke(manager, [RoomType.Treasure, MapPointType.Treasure, null]) is TreasureRoom,
                $"Act {index + 1} can construct a treasure room");
            Check(MultiplayerScalingModel.GetMultiplayerScaling(null, index) ==
                MultiplayerScalingModel.GetMultiplayerScaling(null, index % 3),
                $"Act {index + 1} uses the corresponding native co-op scaling");
        }

        var last = PacketRoundTrip(new MapLocation(new MapCoord(3, 7), count - 1));
        Check(last.actIndex == count - 1, "Native map packets retain the absolute act index");
        AccessTools.Field(typeof(RunManager), "<State>k__BackingField").SetValue(manager, null);
        var map = run.Act.CreateMap(run, false);
        Check(map.BossMapPoint.coord.row == run.Act.GetNumberOfFloors(false) - 1,
            "The last act still generates a normal-length map");

        if (count == ActRotation.Default) continue;
        var selection = (RunLengthSelection)ModelDb.Modifier<RunLengthSelection>().ToMutable();
        selection.ActCount = count;
        var message = PacketRoundTrip(new LobbyBeginRunMessage
        {
            playersInLobby = [], seed = "ACT_ROTATION", act1 = "", modifiers = [selection.ToSerializable()]
        });
        Check(ModifierModel.FromSerializable(message.modifiers.Single()) is RunLengthSelection decoded && decoded.ActCount == count,
            $"Host choice of {count} acts survives the native lobby start packet");
    }

    CheckBossAssignments(firstCycle);
    CheckEliteRotation(firstCycle);
    CheckFurCoat();
    Check(MapActProgress.Format(0, 6) == "第 1 / 6 幕" && MapActProgress.Format(8, 9) == "第 9 / 9 幕",
        "Map progress uses absolute one-based act numbers");

    var earlyProfile = (RunState)RuntimeHelpers.GetUninitializedObject(typeof(RunState));
    var longActs = firstCycle.Concat(altCycle).Concat(firstCycle).Select(act => act.ToMutable()).ToArray();
    var roomSets = longActs.Select(_ => new RoomSet()).ToArray();
    for (var index = 0; index < longActs.Length; index++) longActs[index].SetRooms(roomSets[index]);
    roomSets[1].Ancient = ModelDb.AncientEvent<Pael>();
    roomSets[4].Ancient = ModelDb.AncientEvent<Tezcatara>();
    roomSets[6].Ancient = ModelDb.AncientEvent<Neow>();
    AccessTools.Field(typeof(RunState), "<Acts>k__BackingField").SetValue(earlyProfile, longActs);
    AccessTools.Field(typeof(RunState), "<GameMode>k__BackingField").SetValue(earlyProfile, GameMode.Standard);
    AccessTools.Field(typeof(RunState), "<UnlockState>k__BackingField").SetValue(earlyProfile, UnlockState.none);
    AccessTools.Field(typeof(RunState), "<Rng>k__BackingField").SetValue(earlyProfile, new RunRngSet("ANCIENT_ROTATION"));
    LateActAncients.ReplaceOpeningAncients(earlyProfile, 3);
    Check(!roomSets[0].HasAncient && roomSets[4].Ancient == ModelDb.AncientEvent<Tezcatara>() &&
        new[] { roomSets[1].Ancient, roomSets[3].Ancient, roomSets[4].Ancient, roomSets[6].Ancient }
            .Select(ancient => ancient.Id).Distinct().Count() == 4 &&
        roomSets[3].Ancient is not (Neow or Orobas) && roomSets[6].Ancient is not (Neow or Orobas),
        "Later slot-one acts use different unlocked Ancients without replacing existing non-Neow assignments");

    roomSets[3].Ancient = ModelDb.AncientEvent<Neow>();
    roomSets[6].Ancient = ModelDb.AncientEvent<Neow>();
    LateActAncients.ReplaceOpeningAncients(earlyProfile, 4);
    Check(roomSets[3].Ancient is Neow && roomSets[6].Ancient is not Neow,
        "Loading a save only repairs future ancient rooms");

    var lockedRoute = firstCycle.ToList();
    ActRotation.Extend(lockedRoute, ActRotation.Epic, pools, UnlockState.none, 42);
    Check(lockedRoute.SequenceEqual(firstCycle.Concat(firstCycle).Concat(firstCycle)),
        "Locked maps are excluded and all three slots can fall back independently");

    var alternateOpening = altCycle.ToList();
    ActRotation.Extend(alternateOpening, ActRotation.Long, pools, unlocks, 42);
    Check(alternateOpening.Skip(3).SequenceEqual(firstCycle),
        "The original map is a valid alternative when an alternate opened the run");

    var existingRoute = firstCycle.Concat(altCycle).ToList();
    ActRotation.Extend(existingRoute, ActRotation.Epic, [], unlocks, 42);
    Check(existingRoute.SequenceEqual(firstCycle.Concat(altCycle)), "Existing six-act lists are not extended again");
}

static void CheckFurCoat()
{
    var run = (RunState)RuntimeHelpers.GetUninitializedObject(typeof(RunState));
    var actIndex = AccessTools.Field(typeof(RunState), "_currentActIndex");
    var owner = (Player)RuntimeHelpers.GetUninitializedObject(typeof(Player));
    AccessTools.Field(typeof(Player), "_runState").SetValue(owner, run);
    var coat = (FurCoat)ModelDb.Relic<FurCoat>().ToMutable();
    coat.FurCoatActIndex = 5;
    AccessTools.Property(typeof(FurCoat), "FurCoatCoordCols").SetValue(coat, new[] { 2 });
    AccessTools.Property(typeof(FurCoat), "FurCoatCoordRows").SetValue(coat, new[] { 3 });
    AccessTools.Property(typeof(FurCoat), "FurCoatCoordsSet").SetValue(coat, true);
    var restored = (FurCoat)RelicModel.FromSerializable(PacketRoundTrip(coat.ToSerializable()));
    restored.Owner = owner;
    Check(restored.FurCoatActIndex == 5 && restored.GetMarkedCoords()!.SequenceEqual([new MapCoord(2, 3)]),
        "Fur Coat's original act and coordinates survive native relic serialization");

    var enemy = (Creature)RuntimeHelpers.GetUninitializedObject(typeof(Creature));
    AccessTools.Field(typeof(Creature), "<Side>k__BackingField").SetValue(enemy, CombatSide.Enemy);
    actIndex.SetValue(run, 8);
    // Any attempt to evaluate the inherited map coordinate would fail: this fixture has no active map.
    var combatStart = restored.BeforeCombatStart();
    var reinforcement = restored.AfterCreatureAddedToCombat(enemy);
    Check(combatStart.IsCompletedSuccessfully && reinforcement.IsCompletedSuccessfully,
        "Both Fur Coat combat hooks ignore stale coordinates from a different absolute act");
}

static void CheckEliteRotation(ActModel[] trio)
{
    var native = new EncounterModel[]
    {
        ModelDb.Encounter<ByrdonisElite>(), ModelDb.Encounter<EntomancerElite>(),
        ModelDb.Encounter<PhrogParasiteElite>(), ModelDb.Encounter<KnightsElite>(),
        ModelDb.Encounter<TerrorEelElite>(), ModelDb.Encounter<SoulNexusElite>()
    };
    var run = (RunState)RuntimeHelpers.GetUninitializedObject(typeof(RunState));
    var acts = trio.Concat(trio).Concat(trio).Select(act => act.ToMutable()).ToArray();
    foreach (var act in acts) act.GetRoomsDebug().eliteEncounters.AddRange(native.Concat(native));
    AccessTools.Field(typeof(RunState), "<Acts>k__BackingField").SetValue(run, acts);
    AccessTools.Field(typeof(RunState), "<GameMode>k__BackingField").SetValue(run, GameMode.Standard);

    EliteRotation.Arrange(run);
    Check(acts.Take(3).All(act => act.GetRoomsDebug().eliteEncounters.SequenceEqual(native.Concat(native))),
        "Elite rotation keeps every map's first visit in native order");
    Check(acts.Skip(3).Take(3).All(act => act.GetRoomsDebug().eliteEncounters.Take(3).ToHashSet().SetEquals(native.Skip(3))),
        "A second visit opens with three different elites when available");
    Check(acts.Skip(6).All(act => act.GetRoomsDebug().eliteEncounters[0] == native[0]),
        "Exhausted elite alternatives rotate back to the earliest one");
    var rotated = acts[3].GetRoomsDebug().eliteEncounters.Select(encounter => encounter.Id).ToArray();
    Check(rotated.Order().SequenceEqual(native.Concat(native).Select(encounter => encounter.Id).Order()),
        "Elite rotation keeps the native number of entries for each encounter");
    Check(PacketRoundTrip(acts[3].ToSave()).SerializableRooms.EliteEncounterIds.SequenceEqual(rotated),
        "The rotated elite queue round-trips through native act serialization");
}

static void CheckBossAssignments(ActModel[] trio)
{
    var firstBoss = ModelDb.Encounter<VantomBoss>();
    var alternate = ModelDb.Encounter<CeremonialBeastBoss>();
    var thirdBoss = ModelDb.Encounter<TheKinBoss>();
    var ancient = ModelDb.Event<Neow>();
    var actsField = AccessTools.Field(typeof(RunState), "<Acts>k__BackingField");
    var rngField = AccessTools.Field(typeof(RunState), "<Rng>k__BackingField");
    var ascensionField = AccessTools.Field(typeof(RunState), "<AscensionLevel>k__BackingField");
    var poolField = AccessTools.Field(typeof(ActModel), "_allBossEncounters");

    foreach (var count in new[] { 3, 6, 9 })
    foreach (var ascension in new[] { 0, 9, 10 })
    {
        var run = (RunState)RuntimeHelpers.GetUninitializedObject(typeof(RunState));
        var acts = Enumerable.Range(0, count).Select(index => trio[index % 3].ToMutable()).ToArray();
        actsField.SetValue(run, acts);
        rngField.SetValue(run, new RunRngSet("DOUBLE_BOSSES"));
        ascensionField.SetValue(run, ascension);
        AccessTools.Field(typeof(RunState), "<GameMode>k__BackingField").SetValue(run, GameMode.Standard);
        foreach (var act in acts)
        {
            act.SetRooms(new RoomSet { Boss = firstBoss, Ancient = ancient });
            poolField.SetValue(act, new EncounterModel[] { firstBoss, alternate });
        }

        if (ascension == 10) acts[^1].SetSecondBossEncounter(alternate); // Preselected by the base game.
        ExtendedBosses.Assign(run, 0, rotateExisting: true);
        Check(acts.Select((act, index) => act.HasSecondBoss ==
            (ascension == 10 && (index == count - 1 || count > 3 && index >= 2))).All(ok => ok),
            $"A{ascension}, {count} acts: correct number of bosses per act");

        if (count == 3)
        {
            Check(acts.All(act => act.BossEncounter == firstBoss), "Default runs keep their native first boss selections");
            continue;
        }

        Check(acts[0].BossEncounter == firstBoss && acts[1].BossEncounter == alternate && acts[2].BossEncounter == firstBoss,
            "Repeated first bosses rotate across acts and use the least recent when the pool is exhausted");
        if (ascension != 10) continue;

        Check(acts.Skip(2).All(act => act.SecondBossEncounter == alternate),
            "A10 chooses a different second boss and retains the native final pick");
        Check(ActModel.FromSave(PacketRoundTrip(acts[3].ToSave())).SecondBossEncounter == alternate,
            "Added second boss survives native serialization");

        acts[2].SetSecondBossEncounter(null);
        acts[3].SetSecondBossEncounter(null);
        poolField.SetValue(acts[3], new EncounterModel[] { firstBoss });
        ExtendedBosses.Assign(run, 3, rotateExisting: false);
        Check(acts[2].SecondBossEncounter == null && acts[3].SecondBossEncounter == firstBoss,
            "Resuming can preserve the current map and handle a future single-encounter pool");

        acts[2].SetSecondBossEncounter(alternate);
        acts[3].SetSecondBossEncounter(alternate);
        poolField.SetValue(acts[3], new EncounterModel[] { firstBoss, alternate, thirdBoss });
        ExtendedBosses.Assign(run, 0, rotateExisting: true);
        Check(acts[3].BossEncounter == thirdBoss && acts[3].SecondBossEncounter?.Id != thirdBoss.Id,
            "A fresh candidate takes priority over repeated first and second boss assignments");
    }
}

static T PacketRoundTrip<T>(T value) where T : IPacketSerializable, new()
{
    var writer = new PacketWriter();
    writer.Write(value);
    var reader = new PacketReader();
    reader.Reset(writer.Buffer);
    return reader.Read<T>();
}

static void InitializePacketIds()
{
    var cache = typeof(ModelIdSerializationCache);
    var ids = ModelDb.All.Select(model => ModelDb.GetId(model.GetType())).ToArray();
    var categories = (Dictionary<string, int>)AccessTools.Field(cache, "_categoryNameToNetIdMap").GetValue(null)!;
    foreach (var name in ids.Select(id => id.Category).Distinct()) categories.Add(name, categories.Count);
    var entries = (Dictionary<string, int>)AccessTools.Field(cache, "_entryNameToNetIdMap").GetValue(null)!;
    foreach (var name in ids.Select(id => id.Entry).Distinct()) entries.Add(name, entries.Count);
    var categoryNames = (List<string>)AccessTools.Field(cache, "_netIdToCategoryNameMap").GetValue(null)!;
    categoryNames.Clear();
    categoryNames.AddRange(categories.OrderBy(pair => pair.Value).Select(pair => pair.Key));
    var entryNames = (List<string>)AccessTools.Field(cache, "_netIdToEntryNameMap").GetValue(null)!;
    entryNames.Clear();
    entryNames.AddRange(entries.OrderBy(pair => pair.Value).Select(pair => pair.Key));
    AccessTools.Property(cache, "CategoryIdBitSize").SetValue(null, (int)Math.Ceiling(Math.Log2(categories.Count)));
    AccessTools.Property(cache, "EntryIdBitSize").SetValue(null, (int)Math.Ceiling(Math.Log2(entries.Count)));
    AccessTools.Field(cache, "_initialized").SetValue(null, true);
    AccessTools.Method(cache, "CachePropertiesForType").Invoke(null, [typeof(RunLengthSelection), null, null]);
    AccessTools.Method(cache, "CachePropertiesForType").Invoke(null, [typeof(FurCoat), null, null]);
    AccessTools.Property(cache, "PropertyIdBitSize").SetValue(null, (int)Math.Ceiling(Math.Log2(ModelIdSerializationCache.MaxPropertyId + 1)));
}

static void Check(bool condition, string message)
{
    if (!condition) throw new InvalidOperationException(message);
    Console.WriteLine("PASS: " + message);
}
