"""Read the reference route from an offline pkfmt ZIP using the standard library."""
import hashlib
import json
import sys
import zipfile


def read_entry(archive, entry):
    data = archive.read('registry/' + entry['generated'])
    if hashlib.sha256(data).hexdigest() != entry['sha256']:
        raise ValueError('registry digest mismatch')
    return json.loads(data)


with zipfile.ZipFile(sys.argv[1]) as archive:
    index = json.loads(archive.read('registry/index.json'))
    field = read_entry(archive, index['save_fields']['player.money'])
    families = ['red-blue', 'gold-silver', 'ruby-sapphire']
    for family in families:
        binding = field['bindings'][family + '/en']
        print(family, binding['ksy_path'], binding['codec'], binding['width'])
    for source, target in zip(families, families[1:]):
        key = source + '--' + target
        route = read_entry(archive, index['save_mappings'][key])
        print(key, route['rules'][field['id']]['transform'])
