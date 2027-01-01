"""Compile registry KSY modules with their imported record types."""
import json
import subprocess
import sys
import types
from unittest.mock import patch

import yaml

from tools.kaitai import FORMATS_ROOT

COMPILE = """
const fs = require('fs');
const path = require('path');
const yaml = require('js-yaml');
const compiler = require('kaitai-struct-compiler');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
Promise.all(input.map(async ({file, spec}) => {
  const dir = path.dirname(file);
  const importer = {
    importYaml(name) {
      const p = path.resolve(dir, name.endsWith('.ksy') ? name : name + '.ksy');
      return Promise.resolve(yaml.load(fs.readFileSync(p, 'utf8')));
    }
  };
  const files = await compiler.compile('python', spec, importer, false);
  return files[spec.meta.id+'.py'];
})).then(result => process.stdout.write(JSON.stringify(result)));
"""


def compile_parsers():
    ksy_files = sorted(FORMATS_ROOT.glob('*/*.ksy'))
    specs = [yaml.safe_load(p.read_text()) for p in ksy_files]
    payload = [{'file': str(p), 'spec': s} for p, s in zip(ksy_files, specs, strict=True)]
    sources = json.loads(subprocess.check_output(['node', '-e', COMPILE], text=True,
                                                 input=json.dumps(payload)))
    compiled = {}
    modules = {}
    for path, spec, source in sorted(zip(ksy_files, specs, sources, strict=True), key=lambda row: bool(row[1]["meta"].get("imports"))):
        name = spec["meta"]["id"]
        module = modules[name] = types.ModuleType(name)
        namespace = vars(module)
        with patch.dict(sys.modules, modules):
            exec(source, namespace)
        cls_name = ''.join(part.capitalize() for part in spec['meta']['id'].split('_'))
        compiled[path.relative_to(FORMATS_ROOT.parent).as_posix()] = namespace[cls_name]

    return compiled
