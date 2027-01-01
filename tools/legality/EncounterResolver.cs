#nullable enable
using PKHeX.Core;

internal static class EncounterResolver
{
    private const int SpreadLimit = 4096;
    private const int MaxIV = 31;
    private static readonly GameVersion[] Games =
        [GameVersion.FR, GameVersion.LG, GameVersion.E, GameVersion.R, GameVersion.S];

    private sealed record Origin(GameVersion Game, IEncounterable Template)
    {
        public int Slot => Template is EncounterSlot3 wild ? wild.SlotNumber : -1;
    }

    private static IEnumerable<Origin> Find(PK2 source, ushort[] moves)
    {
        foreach (var game in Games)
        {
            var template = new PK3 { Species = source.Species, Version = game, EXP = source.EXP };
            foreach (var encounter in EncounterMovesetGenerator.GenerateEncounters(template, moves, game).Distinct())
                yield return new Origin(game, encounter);
        }
    }

    private static bool Supported(Origin origin) => origin.Template is EncounterSlot3
        or EncounterStatic3 { IsRoaming: false, FatefulEncounter: false, IsEgg: false };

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

    private static (uint Seed, uint PID)[] MethodOne(int[] ivs)
    {
        uint packed = Pack(ivs);
        Span<uint> seeds = stackalloc uint[LCRNG.MaxCountSeedsIV];
        int count = LCRNGReversal.GetSeedsIVs(seeds, (packed & 0x7FFF) << 16, (packed >> 15) << 16);
        return seeds[..count].ToArray().Select(s => LCRNG.Prev2(s))
            .Select(s => (Seed: s, PID: ClassicEraRNG.GetSequentialPID(s))).OrderBy(x => x.PID).ToArray();
    }

    private static PK3? Candidate(PK2 source, Origin origin, uint seed, uint pid, int[] ivs)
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

    private static object Failure(string error) => new { success = false, error };

    public static object Resolve(PK2 source)
    {
        var all = Find(source, source.Moves).ToArray();
        if (all.Length == 0)
            return Failure(Find(source, []).Any() ? "INCOMPATIBLE_MOVESET" : "NO_COMPATIBLE_ENCOUNTER");
        var supported = all.Where(Supported).ToArray();
        if (supported.Length == 0)
            return Failure("UNSUPPORTED_ENCOUNTER");
        var origins = supported.Where(x => x.Template.LevelMin <= source.CurrentLevel)
            .OrderBy(x => x.Template.Species != source.Species).ThenBy(x => Array.IndexOf(Games, x.Game))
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
                var pk = Candidate(source, origin, choice.Seed, choice.PID, choice.IVs);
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
                        provenance = "unofficial", candidates_evaluated = evaluated }
                };
            }
        }
        return Failure(rejected ? "ILLEGAL_OUTPUT" : "PID_SEARCH_EXHAUSTED");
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
