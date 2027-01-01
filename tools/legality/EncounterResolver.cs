#nullable enable
using PKHeX.Core;

internal static class EncounterResolver
{
    private const int SpreadLimit = 4096;
    private const int MaxIV = 31;
    private static readonly GameVersion[] StrictGames =
        [GameVersion.FR, GameVersion.LG, GameVersion.E, GameVersion.R, GameVersion.S];
    private static readonly GameVersion[] CompatGames =
        [GameVersion.FR, GameVersion.LG, GameVersion.E, GameVersion.R, GameVersion.S, GameVersion.CXD];

    private sealed record Origin(GameVersion Game, IEncounterable Template)
    {
        public int Slot => Template is EncounterSlot3 wild ? wild.SlotNumber : -1;
    }

    private sealed record MovePlan(ushort[] Moves, int[] SourceSlots, object[] Decisions);
    private sealed record TextPlan(string Text, string Decision);

    private static IEnumerable<Origin> Find(PK2 source, ushort[] moves, GameVersion[] games)
    {
        foreach (var game in games)
        {
            var template = new PK3 { Species = source.Species, Version = game, EXP = source.EXP };
            foreach (var encounter in EncounterMovesetGenerator.GenerateEncounters(template, moves, game).Distinct())
                yield return new Origin(game, encounter);
        }
    }

    private static bool SupportedStrict(Origin origin) => origin.Template is EncounterSlot3
        or EncounterStatic3 { IsRoaming: false, FatefulEncounter: false, IsEgg: false };

    private static int CompatPriority(IEncounterable enc) => enc switch
    {
        EncounterStatic3 { IsRoaming: false, FatefulEncounter: false, IsEgg: false } => 0,
        EncounterSlot3 => 1,
        EncounterEgg3 => 2,
        EncounterStatic3 { IsEgg: true } => 3,
        EncounterStatic3 { FatefulEncounter: true, IsEgg: false } => 4,
        EncounterStatic3 { IsRoaming: true } => 5,
        EncounterStatic3XD => 6,
        EncounterStarter3Colo or EncounterGift3Colo => 6,
        EncounterShadow3Colo => 7,
        EncounterShadow3XD => 8,
        EncounterSlot3XD => 9,
        _ => -1,
    };

    private static string EncounterFamily(IEncounterable enc) => enc switch
    {
        EncounterStatic3 { IsRoaming: false, FatefulEncounter: false, IsEgg: false } => "gba_static",
        EncounterSlot3 => "gba_wild",
        EncounterEgg3 => "gba_egg",
        EncounterStatic3 { IsEgg: true } => "gba_gift_egg",
        EncounterStatic3 { FatefulEncounter: true, IsEgg: false } => "gba_fateful_static",
        EncounterStatic3 { IsRoaming: true } => "gba_roaming",
        EncounterStatic3XD or EncounterStarter3Colo or EncounterGift3Colo => "gc_static",
        EncounterShadow3Colo or EncounterShadow3XD => "gc_shadow",
        EncounterSlot3XD => "gc_pokespot",
        _ => "unknown",
    };

    private static string ResolutionMethod(IEncounterable enc) => enc switch
    {
        EncounterSlot3 => "method_h",
        EncounterEgg3 or EncounterStatic3 { IsEgg: true } => "egg",
        EncounterStatic3 { IsRoaming: true } => "roaming",
        EncounterStatic3XD or EncounterStarter3Colo or EncounterGift3Colo
            or EncounterShadow3Colo or EncounterShadow3XD or EncounterSlot3XD => "cxd",
        _ => "method_1",
    };

    private static bool IsEggEncounter(IEncounterable enc) =>
        enc is EncounterEgg3 or EncounterStatic3 { IsEgg: true };

    private static bool IsCxdEncounter(IEncounterable enc) =>
        enc is EncounterStatic3XD or EncounterStarter3Colo or EncounterGift3Colo
            or EncounterShadow3Colo or EncounterShadow3XD or EncounterSlot3XD;

    private static bool IsShadowEncounter(IEncounterable enc) =>
        enc is EncounterShadow3Colo or EncounterShadow3XD;

    private static uint Pack(int[] values)
    {
        uint packed = 0;
        for (int i = 0; i < values.Length; i++)
            packed |= (uint)values[i] << (i * 5);
        return packed;
    }

    private static IEnumerable<(int[] IVs, int Total, int Max)> Spreads(int[] target)
    {
        var queue = new PriorityQueue<int[], (int Total, int Max, uint Packed)>();
        var seen = new HashSet<uint> { Pack(target) };
        queue.Enqueue(target, (0, 0, Pack(target)));
        while (queue.TryDequeue(out var values, out var score))
        {
            yield return (values, score.Total, score.Max);
            for (int i = 0; i < values.Length; i++)
            for (int step = -1; step <= 1; step += 2)
            {
                int next = values[i] + step;
                if (next is < 0 or > MaxIV || (next - target[i]) * step <= 0)
                    continue;
                var copy = (int[])values.Clone();
                copy[i] = next;
                uint key = Pack(copy);
                if (seen.Add(key))
                    queue.Enqueue(copy, (score.Total + 1, Math.Max(score.Max, Math.Abs(next - target[i])), key));
            }
        }
    }

    private static (uint Seed, uint PID)[] MethodOne(int[] ivs, bool reversePid = false)
    {
        uint packed = Pack(ivs);
        Span<uint> seeds = stackalloc uint[LCRNG.MaxCountSeedsIV];
        int count = LCRNGReversal.GetSeedsIVs(seeds, (packed & 0x7FFF) << 16, (packed >> 15) << 16);
        return seeds[..count].ToArray().Select(s => LCRNG.Prev2(s))
            .Select(s => {
                uint pid = ClassicEraRNG.GetSequentialPID(s);
                if (reversePid)
                    pid = (pid >> 16) | (pid << 16);
                return (Seed: s, PID: pid);
            }).OrderBy(x => x.PID).ToArray();
    }

    private static (uint Seed, uint PID)[] MethodCxd(int[] ivs)
    {
        uint packed = Pack(ivs);
        Span<uint> seeds = stackalloc uint[XDRNG.MaxCountSeedsIV];
        int count = XDRNG.GetSeedsIVs(seeds, (packed & 0x7FFF) << 16, (packed >> 15) << 16);
        var results = new List<(uint Seed, uint PID)>(count);
        for (int i = 0; i < count; i++)
        {
            uint s = seeds[i];
            uint s4 = XDRNG.Next4(s);
            uint pidHi = s4 >> 16;
            uint pidLo = XDRNG.Next(s4) >> 16;
            uint pid = (pidHi << 16) | pidLo;
            results.Add((s, pid));
        }
        results.Sort((a, b) => a.PID.CompareTo(b.PID));
        return results.ToArray();
    }

    private static bool MatchesTraits(PK2 source, uint pid, byte ratio)
    {
        if (EntityGender.GetFromPIDAndRatio(pid, ratio) != source.Gender)
            return false;
        if (source.Species == (ushort)Species.Unown && EntityPID.GetUnownForm3(pid) != source.Form)
            return false;
        return true;
    }

    private static uint SynthesizeEggPid(PK2 source, byte ratio)
    {
        for (uint pid = 1; pid < 65536; pid++)
        {
            if (MatchesTraits(source, pid, ratio))
                return pid;
        }
        return 1;
    }

    private static string NormalizeApostrophes(string s) => s.Replace('\u2019', '\'');

    private static bool IsGen3Char(char ch) => ch switch
    {
        >= 'A' and <= 'Z' => true,
        >= 'a' and <= 'z' => true,
        >= '0' and <= '9' => true,
        ' ' or '!' or '?' or '.' or '-' or '·' or '…' or '“' or '”' or '‘' or '\'' or '\u2019'
            or '♂' or '♀' or ',' or '×' or '/' or 'é' => true,
        _ => false,
    };

    private static TextPlan TranscodeGen3(string raw, int maxLen, bool requireNonEmpty = false)
    {
        var chars = new List<char>(raw.Length);
        bool changed = false;
        foreach (char ch in raw)
        {
            if (IsGen3Char(ch))
            {
                chars.Add(ch == '\u2019' ? '\'' : ch);
            }
            else
            {
                changed = true;
                string? fallback = ch switch
                {
                    '\uE081' => "PK",
                    '\uE082' => "MN",
                    '(' or ')' or '[' or ']' => "-",
                    ':' => ".",
                    ';' => ",",
                    '–' or '—' => "-",
                    _ => null,
                };
                if (fallback is not null)
                    chars.AddRange(fallback);
            }
        }
        string text = new string(chars.ToArray());
        bool truncated = text.Length > maxLen;
        if (truncated)
            text = text[..maxLen];
        if (requireNonEmpty && string.IsNullOrWhiteSpace(text))
        {
            text = "TRAINER";
            changed = true;
        }
        string decision = (changed, truncated) switch
        {
            (true, true) => "transcoded_and_truncated",
            (false, true) => "truncated",
            (true, false) => "transcoded",
            _ => "preserved",
        };
        return new TextPlan(text, decision);
    }

    private static TextPlan ResolveNickname(PK2 source)
    {
        if (!source.IsNicknamed)
        {
            string gen3Default = SpeciesName.GetSpeciesNameGeneration(source.Species, (int)LanguageID.English, 3).ToUpperInvariant();
            string decision = NormalizeApostrophes(gen3Default) == NormalizeApostrophes(source.Nickname)
                ? "preserved"
                : "default_species_name";
            return new TextPlan(gen3Default, decision);
        }
        return TranscodeGen3(source.Nickname, 10, requireNonEmpty: true);
    }

    private static TextPlan ResolveTrainerName(PK2 source) => TranscodeGen3(source.OriginalTrainerName, 7, requireNonEmpty: true);

    private static bool IsCompatiblePokerus(PK2 source)
    {
        if (source.PokerusStrain == 0)
            return source.PokerusDays == 0;
        int maxDays = (source.PokerusStrain & 3) + 1;
        return source.PokerusDays <= maxDays;
    }

    private static PK3? CandidateStrict(PK2 source, Origin origin, uint seed, uint pid, int[] ivs)
    {
        var enc = origin.Template;
        byte level = enc.LevelMin;
        if (enc is EncounterSlot3 wild)
        {
            var ratio = PersonalTable.E[enc.Species].Gender;
            var gender = EntityGender.GetFromPIDAndRatio(pid, ratio);
            var range = new EncounterCriteria { LevelMin = level, LevelMax = Math.Min(enc.LevelMax, source.CurrentLevel) };
            var lead = MethodH.GetSeed(wild, seed, origin.Game == GameVersion.E, gender, range);
            if (!lead.IsValid)
                return null;
            var roll = MethodH.SkipToLevelRand(wild, lead.Seed) >> 16;
            level = (byte)MethodH.GetRandomLevel(wild, roll, lead.Lead);
            if (level > source.CurrentLevel)
                return null;
        }

        // Gen II has no SID. Choose a trainer/PID XOR of zero for shiny and eight otherwise.
        ushort sid = (ushort)(source.TID16 ^ pid ^ (pid >> 16) ^ (source.IsShiny ? 0u : 8u));
        var pk = new PK3
        {
            Species = source.Species, Version = origin.Game, EXP = source.EXP,
            PID = pid, SID16 = sid, TID16 = source.TID16, IV32 = Pack(ivs),
            Language = (int)LanguageID.English, OriginalTrainerName = source.OriginalTrainerName,
            Nickname = source.Nickname, MetLocation = enc.Location, MetLevel = level,
            Ball = (byte)(enc.FixedBall == Ball.None ? Ball.Poke : enc.FixedBall),
            OriginalTrainerFriendship = source.OriginalTrainerFriendship,
            Move1_PPUps = source.Move1_PPUps, Move2_PPUps = source.Move2_PPUps,
            Move3_PPUps = source.Move3_PPUps, Move4_PPUps = source.Move4_PPUps,
        };
        pk.SetMoves(source.Moves);
        pk.HealPP();
        pk.RefreshAbility((int)(pid & 1));
        pk.RefreshChecksum();
        return pk;
    }

    private static PK3? CandidateCompat(
        PK2 source, Origin origin, uint seed, uint pid, int[] ivs,
        MovePlan movePlan, TextPlan nickPlan, TextPlan otPlan)
    {
        var enc = origin.Template;
        if (enc is EncounterShadow3XD && source.IsShiny)
            return null;

        byte level = enc.LevelMin;
        ushort location = enc.Location;
        if (IsEggEncounter(enc))
        {
            level = 0;
            if (location == 0)
                location = origin.Game is GameVersion.FR or GameVersion.LG ? (ushort)Locations.HatchLocationFRLG : (ushort)Locations.HatchLocationRSE;
        }
        else if (enc is EncounterSlot3 wild)
        {
            var ratio = PersonalTable.E[enc.Species].Gender;
            var gender = EntityGender.GetFromPIDAndRatio(pid, ratio);
            var range = new EncounterCriteria { LevelMin = level, LevelMax = Math.Min(enc.LevelMax, source.CurrentLevel) };
            var lead = MethodH.GetSeed(wild, seed, origin.Game == GameVersion.E, gender, range);
            if (!lead.IsValid)
                return null;
            var roll = MethodH.SkipToLevelRand(wild, lead.Seed) >> 16;
            level = (byte)MethodH.GetRandomLevel(wild, roll, lead.Lead);
            if (level > source.CurrentLevel)
                return null;
        }

        ushort sid = (ushort)(source.TID16 ^ pid ^ (pid >> 16) ^ (source.IsShiny ? 0u : 8u));
        int[] srcUps = [source.Move1_PPUps, source.Move2_PPUps, source.Move3_PPUps, source.Move4_PPUps];
        int[] dstUps = new int[4];
        for (int i = 0; i < 4; i++)
        {
            int srcSlot = movePlan.SourceSlots[i];
            dstUps[i] = srcSlot >= 0 ? srcUps[srcSlot] : 0;
        }

        var pk = new PK3
        {
            Species = source.Species, Version = origin.Game, EXP = source.EXP,
            PID = pid, SID16 = sid, TID16 = source.TID16, IV32 = Pack(ivs),
            Language = (int)LanguageID.English, OriginalTrainerName = otPlan.Text,
            Nickname = nickPlan.Text, MetLocation = location, MetLevel = level,
            Ball = (byte)(enc.FixedBall == Ball.None ? Ball.Poke : enc.FixedBall),
            OriginalTrainerFriendship = source.OriginalTrainerFriendship,
            Move1_PPUps = dstUps[0], Move2_PPUps = dstUps[1],
            Move3_PPUps = dstUps[2], Move4_PPUps = dstUps[3],
        };
        if (enc is EncounterStatic3 { FatefulEncounter: true })
            pk.FatefulEncounter = true;
        if (IsShadowEncounter(enc))
            pk.RibbonNational = true;
        if (IsCompatiblePokerus(source))
        {
            pk.PokerusStrain = source.PokerusStrain;
            pk.PokerusDays = source.PokerusDays;
        }

        if (movePlan.Moves[0] != 0)
        {
            pk.SetMoves(movePlan.Moves);
        }
        else
        {
            Span<ushort> suggested = stackalloc ushort[4];
            new LegalityAnalysis(pk).GetSuggestedCurrentMoves(suggested);
            pk.SetMoves(suggested);
        }
        pk.HealPP();
        pk.RefreshAbility((int)(pid & 1));
        pk.RefreshChecksum();
        return pk;
    }

    private static IEnumerable<MovePlan> MoveSubsets(ushort[] srcMoves)
    {
        var present = new List<(ushort Move, int Slot)>();
        for (int i = 0; i < srcMoves.Length; i++)
        {
            if (srcMoves[i] != 0)
                present.Add((srcMoves[i], i));
        }

        int n = present.Count;
        for (int dropCount = 0; dropCount <= n; dropCount++)
        {
            int keepCount = n - dropCount;
            foreach (var keptIndices in Combinations(n, keepCount))
            {
                var keptSet = new HashSet<int>(keptIndices);
                var moves = new ushort[4];
                var slots = new int[] { -1, -1, -1, -1 };
                int pos = 0;
                foreach (int idx in keptIndices)
                {
                    moves[pos] = present[idx].Move;
                    slots[pos] = present[idx].Slot;
                    pos++;
                }
                var decisions = new List<object>();
                for (int idx = 0; idx < n; idx++)
                {
                    var item = present[idx];
                    if (keptSet.Contains(idx))
                    {
                        int newPos = Array.IndexOf(slots, item.Slot);
                        decisions.Add(new {
                            source_slot = item.Slot,
                            target_slot = newPos,
                            source_move = item.Move,
                            target_move = item.Move,
                            action = newPos == item.Slot ? "preserved" : "reordered",
                        });
                    }
                    else
                    {
                        decisions.Add(new {
                            source_slot = item.Slot,
                            target_slot = -1,
                            source_move = item.Move,
                            target_move = (ushort)0,
                            action = "dropped",
                            reason = "Incompatible with Gen III encounter learnset",
                        });
                    }
                }
                yield return new MovePlan(moves, slots, decisions.ToArray());
            }
        }
    }

    private static IEnumerable<int[]> Combinations(int n, int k)
    {
        if (k == 0)
        {
            yield return [];
            yield break;
        }
        int[] current = new int[k];
        IEnumerable<int[]> Recurse(int start, int depth)
        {
            if (depth == k)
            {
                yield return (int[])current.Clone();
                yield break;
            }
            for (int i = start; i <= n - (k - depth); i++)
            {
                current[depth] = i;
                foreach (var res in Recurse(i + 1, depth + 1))
                    yield return res;
            }
        }
        foreach (var res in Recurse(0, 0))
            yield return res;
    }

    private static object Failure(string error) => new { success = false, error };

    public static object Resolve(PK2 source, bool compatibility = false) =>
        compatibility ? ResolveCompatibility(source) : ResolveStrict(source);

    private static object ResolveStrict(PK2 source)
    {
        var all = Find(source, source.Moves, StrictGames).ToArray();
        if (all.Length == 0)
            return Failure(Find(source, [], StrictGames).Any() ? "INCOMPATIBLE_MOVESET" : "NO_COMPATIBLE_ENCOUNTER");
        var supported = all.Where(SupportedStrict).ToArray();
        if (supported.Length == 0)
            return Failure("UNSUPPORTED_ENCOUNTER");
        var origins = supported.Where(x => x.Template.LevelMin <= source.CurrentLevel)
            .OrderBy(x => x.Template.Species != source.Species).ThenBy(x => Array.IndexOf(StrictGames, x.Game))
            .ThenBy(x => x.Template.Location).ThenBy(x => x.Slot).ToArray();
        if (origins.Length == 0)
            return Failure("INCOMPATIBLE_LEVEL");

        int[] target = new int[6];
        source.GetIVs(target);
        for (int i = 0; i < target.Length; i++)
            target[i] = target[i] * 2 + 1;

        int evaluated = 0;
        bool rejected = false;
        var ratio = PersonalTable.E[source.Species].Gender;
        foreach (var group in Spreads(target).Take(SpreadLimit).GroupAdjacentByDistance())
        {
            var choices = group.SelectMany(s => MethodOne(s).Select(x => (x.Seed, x.PID, IVs: s)))
                .Where(x => EntityGender.GetFromPIDAndRatio(x.PID, ratio) == source.Gender)
                .OrderBy(x => x.PID).ToArray();
            foreach (var origin in origins)
            foreach (var choice in choices)
            {
                evaluated++;
                var pk = CandidateStrict(source, origin, choice.Seed, choice.PID, choice.IVs);
                if (pk is null)
                    continue;
                if (pk.Gender != source.Gender || pk.IsShiny != source.IsShiny ||
                    pk.Nickname != source.Nickname || pk.OriginalTrainerName != source.OriginalTrainerName ||
                    pk.CurrentLevel != source.CurrentLevel || pk.Form != source.Form)
                    return Failure("IDENTITY_MISMATCH");
                var check = new LegalityAnalysis(pk);
                if (!check.Parsed || !check.Valid)
                {
                    rejected = true;
                    continue;
                }
                return new {
                    success = true,
                    recipe = new { pid = pk.PID, sid = pk.SID16, game = (byte)pk.Version,
                        location = pk.MetLocation, level = pk.MetLevel, ball = pk.Ball, ivs = choice.IVs },
                    resolution = new { method = origin.Slot < 0 ? "method_1" : "method_h",
                        encounter_family = EncounterFamily(origin.Template), mode = "strict",
                        provenance = "unofficial", candidates_evaluated = evaluated }
                };
            }
        }
        return Failure(rejected ? "ILLEGAL_OUTPUT" : "PID_SEARCH_EXHAUSTED");
    }

    private static object ResolveCompatibility(PK2 source)
    {
        var anyAtAll = Find(source, [], CompatGames).ToArray();
        if (anyAtAll.Length == 0)
            return Failure("NO_COMPATIBLE_ENCOUNTER");
        var anySupported = anyAtAll.Where(o => CompatPriority(o.Template) >= 0).ToArray();
        if (anySupported.Length == 0)
            return Failure("UNSUPPORTED_ENCOUNTER");
        if (!anySupported.Any(o => o.Template.LevelMin <= source.CurrentLevel))
            return Failure("INCOMPATIBLE_LEVEL");

        var nickPlan = ResolveNickname(source);
        var otPlan = ResolveTrainerName(source);
        var ratio = PersonalTable.E[source.Species].Gender;

        int[] target = new int[6];
        source.GetIVs(target);
        for (int i = 0; i < target.Length; i++)
            target[i] = target[i] * 2 + 1;

        int evaluated = 0;
        bool rejected = false;
        bool sawIdentityMismatch = false;
        var failedFamilies = new HashSet<string>();
        var failedChecks = new HashSet<string>();

        foreach (var movePlan in MoveSubsets(source.Moves))
        {
            ushort[] queryMoves = movePlan.Moves.Where(m => m != 0).ToArray();
            var origins = Find(source, queryMoves, CompatGames)
                .Where(o => CompatPriority(o.Template) >= 0 && o.Template.LevelMin <= source.CurrentLevel)
                .OrderBy(o => CompatPriority(o.Template))
                .ThenBy(o => o.Template.Species != source.Species)
                .ThenBy(o => Array.IndexOf(CompatGames, o.Game))
                .ThenBy(o => o.Template.Location)
                .ThenBy(o => o.Slot)
                .ToArray();
            if (origins.Length == 0)
                continue;

            // 1. Try uncorrelated Egg encounters first among egg origins if no earlier GBA static/wild matched?
            // Keep deterministic origin priority: evaluate non-correlated Egg origins directly when encountered,
            // and RNG-correlated origins (Method 1/H/Roaming/CXD) via minimal-IV-deviation BFS.
            var eggOrigins = origins.Where(o => IsEggEncounter(o.Template)).ToArray();
            var roamingBugOrigins = origins.Where(o => o.Template is EncounterStatic3 { IsRoaming: true } && o.Game != GameVersion.E).ToArray();
            var gbaRngOrigins = origins.Where(o => !IsEggEncounter(o.Template) && !IsCxdEncounter(o.Template)
                && !(o.Template is EncounterStatic3 { IsRoaming: true } && o.Game != GameVersion.E)).ToArray();
            var cxdOrigins = origins.Where(o => IsCxdEncounter(o.Template)).ToArray();
            bool isUnown = source.Species == (ushort)Species.Unown;

            // Try GBA static/wild/fateful/Emerald-roaming first using minimal-IV BFS
            if (gbaRngOrigins.Length > 0)
            {
                foreach (var group in Spreads(target).Take(SpreadLimit).GroupAdjacentByDistance())
                {
                    var choices = group.SelectMany(s => MethodOne(s, reversePid: isUnown).Select(x => (x.Seed, x.PID, IVs: s)))
                        .Where(x => MatchesTraits(source, x.PID, ratio))
                        .OrderBy(x => x.PID).ToArray();
                    foreach (var origin in gbaRngOrigins)
                    foreach (var choice in choices)
                    {
                        evaluated++;
                        var pk = CandidateCompat(source, origin, choice.Seed, choice.PID, choice.IVs, movePlan, nickPlan, otPlan);
                        if (pk is null)
                            continue;
                        if (!SemanticIdentityMatches(source, pk, nickPlan, otPlan))
                        {
                            sawIdentityMismatch = true;
                            continue;
                        }
                        var check = new LegalityAnalysis(pk);
                        if (!check.Parsed || !check.Valid)
                        {
                            rejected = true;
                            failedFamilies.Add(EncounterFamily(origin.Template));
                            foreach (var r in check.Results.Where(r => !r.Valid))
                                failedChecks.Add($"{r.Identifier}:{r.Result}");
                            continue;
                        }
                        return BuildSuccess(source, pk, origin, choice.IVs, movePlan, nickPlan, otPlan, evaluated);
                    }
                }
            }

            // Try GBA Egg / Gift Egg encounters (exact target IVs!)
            if (eggOrigins.Length > 0)
            {
                uint eggPid = SynthesizeEggPid(source, ratio);
                foreach (var origin in eggOrigins)
                {
                    evaluated++;
                    var pk = CandidateCompat(source, origin, 0, eggPid, target, movePlan, nickPlan, otPlan);
                    if (pk is null)
                        continue;
                    if (!SemanticIdentityMatches(source, pk, nickPlan, otPlan))
                    {
                        sawIdentityMismatch = true;
                        continue;
                    }
                    var check = new LegalityAnalysis(pk);
                    if (!check.Parsed || !check.Valid)
                    {
                        rejected = true;
                        failedFamilies.Add(EncounterFamily(origin.Template));
                        foreach (var r in check.Results.Where(r => !r.Valid))
                            failedChecks.Add($"{r.Identifier}:{r.Result}");
                        continue;
                    }
                    return BuildSuccess(source, pk, origin, target, movePlan, nickPlan, otPlan, evaluated);
                }
            }

            // Try FR/LG/R/S Roaming encounters (roaming IV bug: HP 0..31, Atk 0..7, others 0)
            if (roamingBugOrigins.Length > 0)
            {
                int[] roamTarget = [target[0], Math.Min(7, target[1]), 0, 0, 0, 0];
                foreach (var group in Spreads(roamTarget).Where(s => s.IVs[1] <= 7 && s.IVs[2] == 0 && s.IVs[3] == 0 && s.IVs[4] == 0 && s.IVs[5] == 0).Take(256).GroupAdjacentByDistance())
                {
                    var choices = group.SelectMany(s => MethodOne(s).Select(x => (x.Seed, x.PID, IVs: s)))
                        .Where(x => MatchesTraits(source, x.PID, ratio))
                        .OrderBy(x => x.PID).ToArray();
                    foreach (var origin in roamingBugOrigins)
                    foreach (var choice in choices)
                    {
                        evaluated++;
                        var pk = CandidateCompat(source, origin, choice.Seed, choice.PID, choice.IVs, movePlan, nickPlan, otPlan);
                        if (pk is null)
                            continue;
                        if (!SemanticIdentityMatches(source, pk, nickPlan, otPlan))
                        {
                            sawIdentityMismatch = true;
                            continue;
                        }
                        var check = new LegalityAnalysis(pk);
                        if (!check.Parsed || !check.Valid)
                        {
                            rejected = true;
                            failedFamilies.Add(EncounterFamily(origin.Template));
                            foreach (var r in check.Results.Where(r => !r.Valid))
                                failedChecks.Add($"{r.Identifier}:{r.Result}");
                            continue;
                        }
                        return BuildSuccess(source, pk, origin, choice.IVs, movePlan, nickPlan, otPlan, evaluated);
                    }
                }
            }

            // Try GameCube Colosseum / XD encounters (CXD RNG)
            if (cxdOrigins.Length > 0)
            {
                foreach (var group in Spreads(target).Take(SpreadLimit).GroupAdjacentByDistance())
                {
                    var choices = group.SelectMany(s => MethodCxd(s).Select(x => (x.Seed, x.PID, IVs: s)))
                        .Where(x => MatchesTraits(source, x.PID, ratio))
                        .OrderBy(x => x.PID).ToArray();
                    foreach (var origin in cxdOrigins)
                    foreach (var choice in choices)
                    {
                        evaluated++;
                        var pk = CandidateCompat(source, origin, choice.Seed, choice.PID, choice.IVs, movePlan, nickPlan, otPlan);
                        if (pk is null)
                            continue;
                        if (!SemanticIdentityMatches(source, pk, nickPlan, otPlan))
                        {
                            sawIdentityMismatch = true;
                            continue;
                        }
                        var check = new LegalityAnalysis(pk);
                        if (!check.Parsed || !check.Valid)
                        {
                            rejected = true;
                            failedFamilies.Add(EncounterFamily(origin.Template));
                            foreach (var r in check.Results.Where(r => !r.Valid))
                                failedChecks.Add($"{r.Identifier}:{r.Result}");
                            continue;
                        }
                        return BuildSuccess(source, pk, origin, choice.IVs, movePlan, nickPlan, otPlan, evaluated);
                    }
                }
            }
        }

        return new {
            success = false,
            error = rejected ? "ILLEGAL_OUTPUT" : sawIdentityMismatch ? "IDENTITY_MISMATCH" : "PID_SEARCH_EXHAUSTED",
            failed_families = failedFamilies.OrderBy(x => x).ToArray(),
            failed_checks = failedChecks.OrderBy(x => x).ToArray(),
        };
    }

    private static bool SemanticIdentityMatches(PK2 source, PK3 pk, TextPlan nickPlan, TextPlan otPlan)
    {
        if (pk.Species != source.Species || pk.Gender != source.Gender || pk.IsShiny != source.IsShiny ||
            pk.CurrentLevel != source.CurrentLevel || pk.Form != source.Form)
            return false;
        if (!source.IsNicknamed && pk.IsNicknamed)
            return false;
        if (NormalizeApostrophes(pk.Nickname) != NormalizeApostrophes(nickPlan.Text))
            return false;
        if (NormalizeApostrophes(pk.OriginalTrainerName) != NormalizeApostrophes(otPlan.Text))
            return false;
        return true;
    }

    private static object BuildSuccess(
        PK2 source, PK3 pk, Origin origin, int[] ivs,
        MovePlan movePlan, TextPlan nickPlan, TextPlan otPlan, int evaluated)
    {
        ushort[] finalMoves = [pk.Move1, pk.Move2, pk.Move3, pk.Move4];
        var moveDecisions = movePlan.Moves[0] != 0
            ? movePlan.Decisions
            : movePlan.Decisions.Concat(finalMoves.Where(m => m != 0).Select((m, idx) => (object)new {
                source_slot = -1,
                target_slot = idx,
                source_move = (ushort)0,
                target_move = m,
                action = "replaced",
                reason = "Populated legal Gen III move because no original moves were compatible",
            })).ToArray();

        return new {
            success = true,
            recipe = new {
                pid = pk.PID,
                sid = pk.SID16,
                game = (byte)pk.Version,
                location = pk.MetLocation,
                level = pk.MetLevel,
                ball = pk.Ball,
                ivs,
                moves = finalMoves,
                nickname = NormalizeApostrophes(pk.Nickname),
                trainer_name = NormalizeApostrophes(pk.OriginalTrainerName),
                fateful = pk.FatefulEncounter,
                national_ribbon = pk.RibbonNational,
                ot_gender = pk.OriginalTrainerGender,
            },
            resolution = new {
                method = ResolutionMethod(origin.Template),
                encounter_family = EncounterFamily(origin.Template),
                mode = "compatibility",
                provenance = "unofficial",
                candidates_evaluated = evaluated,
                decisions = new {
                    moves = moveDecisions,
                    identity = new {
                        nickname = nickPlan.Decision,
                        trainer_name = otPlan.Decision,
                        gender = "preserved",
                        shininess = "preserved",
                        form = "preserved",
                        pokerus = IsCompatiblePokerus(source) ? "preserved" : "reset",
                    },
                },
            },
        };
    }

    private static IEnumerable<List<int[]>> GroupAdjacentByDistance(
        this IEnumerable<(int[] IVs, int Total, int Max)> spreads)
    {
        List<int[]> group = [];
        (int, int) score = (0, 0);
        foreach (var spread in spreads)
        {
            if (score != (spread.Total, spread.Max))
            {
                yield return group;
                group = [];
                score = (spread.Total, spread.Max);
            }
            group.Add(spread.IVs);
        }
        yield return group;
    }
}
