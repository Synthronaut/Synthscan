"""Build the obtainable blueprint delta and native lookup for one game patch."""
import argparse
import ast
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blueprint_strings import item_key


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def recipe_index(game):
    result = {}
    for row in game.get('blueprints', []):
        if not isinstance(row, dict) or not row.get('name'):
            continue
        parts = []
        for slot in row.get('slots') or []:
            material = str(slot.get('material') or '').strip()
            amount = slot.get('amount')
            unit = str(slot.get('unit') or 'units')
            if material and isinstance(amount, (int, float)):
                parts.append(f'{material} {amount:g} {unit}')
        if parts:
            result.setdefault(item_key(row['name']), '; '.join(parts))
    return result


def build(catalog_path, baseline_path, game_path, patch):
    catalog = load_json(catalog_path)
    baseline = load_json(baseline_path)
    game = load_json(game_path) if game_path and Path(game_path).exists() else {}
    old_names = {item_key(name) for name in baseline.get('names', [])}
    recipes = recipe_index(game)
    added, seen = [], set()
    for name, row in catalog.items():
        if not isinstance(row, dict) or row.get('isReward') is not True or not name:
            continue
        display = row.get('name') or name
        key = item_key(display)
        if not key or key in old_names or key in seen:
            continue
        seen.add(key)
        materials = recipes.get(key, '')
        # The current 5.0 DCB gives this reward a recipe; older reference
        # exports omit its resulting consumable row.
        if key == item_key('Cambio SRT Canister'):
            materials = 'Recycled Material Composite 0.03 SCU'
        added.append(dict(name=display, category=row.get('category', ''), type=row.get('type_tag', ''),
                          location=row.get('location', ''), cost=row.get('cost', {}),
                          recipe_materials=materials, recipe_verified=bool(materials)))
    added.sort(key=lambda row: item_key(row['name']))
    return dict(schema=1, patch=patch, baseline=baseline.get('patch', 'previous patch'),
                count=len(added), blueprints=added)


def cpp_string(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def write_native_lookup(delta, path):
    rows = [f'    {{{cpp_string(row["name"])}, {cpp_string(row["recipe_materials"])}, {"true" if row["recipe_verified"] else "false"}}},'
            for row in delta['blueprints']]
    text = '#pragma once\n\nnamespace SCMiner {\nstruct PatchBlueprintInfo { const char* name; const char* materials; bool recipeAvailable; };\n'
    text += f'inline constexpr const char* PATCH_BLUEPRINT_PATCH = {cpp_string(delta["patch"])};\n'
    text += 'inline const PatchBlueprintInfo PATCH_BLUEPRINTS[] = {\n' + '\n'.join(rows) + '\n};\n'
    text += f'inline constexpr int PATCH_BLUEPRINT_COUNT = {len(rows)};\n}}  // namespace SCMiner\n'
    Path(path).write_text(text, encoding='utf-8', newline='\n')


def append_native_placeholders(delta, path):
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    marker = 'inline const CraftBlueprint CRAFT_BLUEPRINTS[] = {'
    start = text.index(marker) + len(marker)
    end = text.index('\n};', start)
    body = text[start:end]
    names = set()
    for literal in re.findall(r'^\s*\{\s*("(?:\\.|[^"\\])*")\s*,\s*\d+,', body, re.M):
        names.add(ast.literal_eval(literal).casefold())
    added = [row for row in delta['blueprints'] if row['name'].casefold() not in names]
    if added:
        rows = [f'    {{{cpp_string(row["name"])}, 0, 0, -1, -1, "", 0, 0, 0, false, 0, 0, 0, 0}},' for row in added]
        body += '\n    // Patch rewards without a verified local crafting recipe.\n' + '\n'.join(rows)
        text = text[:start] + body + text[end:]
    count = len(re.findall(r'^\s*\{\s*"(?:\\.|[^"\\])*"\s*,\s*\d+,', body, re.M))
    text, replaced = re.subn(r'(inline constexpr int CRAFT_BLUEPRINT_COUNT = )\d+(;)', rf'\g<1>{count}\2', text, count=1)
    if not replaced:
        raise ValueError('Could not update CRAFT_BLUEPRINT_COUNT')
    path.write_text(text, encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--patch', required=True)
    parser.add_argument('--baseline', default=str(ROOT/'data/blueprint_patch_baseline_4.10.3.json'))
    parser.add_argument('--catalog', default=str(ROOT/'blueprints_catalog.json'))
    parser.add_argument('--game-catalog', default=str(ROOT/'data/local_game_catalog.json'))
    parser.add_argument('--output', default=str(ROOT/'data/blueprints_new_this_patch.json'))
    parser.add_argument('--native-header', default=str(ROOT/'native/synthscan/include/PatchBlueprints.h'))
    parser.add_argument('--crafting-header', default=str(ROOT/'native/synthscan/include/CraftingData.h'))
    args = parser.parse_args()
    delta = build(args.catalog, args.baseline, args.game_catalog, args.patch)
    Path(args.output).write_text(json.dumps(delta, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
    write_native_lookup(delta, args.native_header)
    append_native_placeholders(delta, args.crafting_header)
    print(f"{delta['patch']}: {delta['count']} obtainable additions against {delta['baseline']}")


if __name__ == '__main__':
    main()
