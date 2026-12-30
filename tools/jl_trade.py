"""Extract one PKJL slot from the two aligned Gen2ToGen2LinkComms buffers."""
from struct import unpack

SPECIES_COUNT = 402
MOVE_COUNT = 431
PARTY = 6
NAME = 11
MON = 48
INDEX = 10
INDEX_BYTES = PARTY * INDEX
COUNT = NAME
LIST = COUNT + 1
MONS = LIST + PARTY + 1 + 2
TRAINERS = MONS + PARTY * MON
NICKNAMES = TRAINERS + PARTY * NAME
PARTY_BYTES = NICKNAMES + PARTY * NAME
ESCAPED = b'\xfd\xfe'
EGG = 0xfd
TERMINATOR = 0xff


def extract_slot(party: bytes, indexes: bytes, slot: int) -> bytes:
    """Party data after serial patching and staged index data through the first checksum."""
    if len(party) != PARTY_BYTES or len(indexes) != INDEX_BYTES + len(ESCAPED) + 1:
        raise ValueError('expected a complete aligned party and index list')
    count = party[COUNT]
    if not 0 <= slot < count <= PARTY or party[LIST+count] != TERMINATOR:
        raise ValueError('invalid party slot or terminator')
    replacements = indexes[INDEX_BYTES:-1]
    if len(set(replacements)) != len(ESCAPED) or any(x in indexes[:-1] for x in ESCAPED):
        raise ValueError('invalid index escaping')
    checksum = 4
    for byte in indexes[:-1]:
        checksum += byte
        if checksum > 0xff:
            checksum = (checksum - 0xfc) & 0xff
    if indexes[-1] != (-checksum & 0xff):
        raise ValueError('bad link index checksum')
    decoded = indexes[:INDEX_BYTES].translate(bytes.maketrans(replacements, ESCAPED))
    start = slot * INDEX
    ids = decoded[start:start+INDEX]
    species, *moves = unpack('<5H', ids)
    if not 1 <= species <= SPECIES_COUNT or any(move > MOVE_COUNT for move in moves):
        raise ValueError('unknown Original link index')
    marker = party[LIST+slot]
    mon = MONS + slot * MON
    ot = TRAINERS + slot * NAME
    nick = NICKNAMES + slot * NAME
    if marker not in (party[mon], EGG):
        raise ValueError('inconsistent party marker')
    return bytes([marker]) + party[mon:mon+MON] + party[ot:ot+NAME] + party[nick:nick+NAME] + ids
