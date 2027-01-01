using PKHeX.Core;
using System.Text.Json;

var data = File.ReadAllBytes(args[1]);
if (args[0] == "resolve-pk3")
{
    bool compatibility = false;
    for (int i = 2; i < args.Length - 1; i++)
    {
        if (args[i] == "--mode")
            compatibility = args[i + 1].Equals("compatibility", StringComparison.OrdinalIgnoreCase);
    }
    Console.WriteLine(JsonSerializer.Serialize(EncounterResolver.Resolve(PokeList2.ReadFromSingle(data), compatibility)));
    return;
}

PKM pk = args[0] switch
{
    "pk1" => PokeList1.ReadFromSingle(data),
    "pk2" => PokeList2.ReadFromSingle(data),
    "pk3" => new PK3(data),
    "pk4" => new PK4(data),
    "pk5" => new PK5(data),
    _ => throw new ArgumentException("Unrecognized record format")
};
var analysis = new LegalityAnalysis(pk);
var ivs = new int[6];
pk.GetIVs(ivs);
var storage = new byte[data.Length];
if (pk.Format >= 3) pk.WriteEncryptedDataStored(storage);
Console.WriteLine(JsonSerializer.Serialize(new {
    analysis.Parsed, analysis.Valid, report = analysis.Report(),
    encounter = analysis.EncounterMatch.ToString(),
    pk.Species, pk.Form, pk.Nickname, pk.OriginalTrainerName, pk.TID16, pk.EXP, pk.CurrentLevel,
    pk.Moves, pk.Gender, pk.IsShiny, pk.IsNicknamed, IVs = ivs, pk.HeldItem,
    pk.PID, pk.SID16, pk.Ability, pk.MetLocation, pk.Version, pk.Ball,
    pk.OriginalTrainerFriendship, pk.Nature, pk.MetLevel, pk.MetDate,
    Pokerus = (pk.PokerusStrain << 4) | pk.PokerusDays,
    PPups = new[] {pk.Move1_PPUps, pk.Move2_PPUps, pk.Move3_PPUps, pk.Move4_PPUps},
    EVs = new[] {pk.EV_HP, pk.EV_ATK, pk.EV_DEF, pk.EV_SPE, pk.EV_SPA, pk.EV_SPD}, pk.Move1_PP, pk.Move2_PP, pk.Move3_PP, pk.Move4_PP,
    encrypted = pk.Format >= 3 ? Convert.ToHexString(storage) : null
}));
