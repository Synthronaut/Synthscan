"""Build compact, build-specific estimates from our installed StarBreaker export."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blueprint_strings import item_key
from game_records import GameRecords, walk_nodes


def build(records, localization, recipes):
    store = GameRecords(records, localization)
    root = store.root / 'libs/foundry/records'
    shipped = json.loads((ROOT / 'blueprints_catalog.json').read_text(encoding='utf8'))
    names = {item_key(row['name']): row['name'] for row in shipped.values() if row.get('isReward') is True}
    lookup = {bp['native_id']: names[item_key(bp['name'])] for bp in recipes['blueprints']
              if bp.get('native_id') and item_key(bp['name']) in names}
    result, conflicts = {}, set()

    def reputation(params):
        if not all(params.get(k) for k in ('reward', 'factionReputation', 'reputationScope')):
            return
        value = store.value(params['reward'])['reputationAmount']
        faction = store.text(store.value(params['factionReputation'])['displayName'])
        scope = store.value(params['reputationScope'])['scopeName']
        if value and faction:
            return [faction, scope, value]

    def insert(key, effects):
        key = key.lower()
        row = {}
        rep, pool = [], set()
        for effect in effects:
            kind = effect['_Type_']
            if not (effect.get('missionResults') or [False])[0]:
                continue
            if kind == 'ContractResult_LegacyReputation':
                entry = reputation(effect['contractResultReputationAmounts'])
                if entry:
                    rep.append(entry)
            elif kind == 'BlueprintRewards' and effect.get('chance', 0) > 0:
                row['pool'] = True
                for reward in store.value(effect['blueprintPool'])['blueprintRewards']:
                    if reward.get('weight', 0) > 0 and reward.get('blueprintRecord'):
                        name = lookup.get(store.resolve(reward['blueprintRecord'])['_RecordId_'])
                        if name:
                            pool.add(name)
            elif kind == 'ContractResult_CalculatedReward':
                row['calculated'] = True
            elif kind == 'ContractResult_Reward':
                reward = effect['contractReward']
                if reward.get('currencyType') == 'UEC' and reward.get('reward', 0) > 0:
                    row['base_uec'] = reward['reward']
        if rep:
            row['rep'] = rep
        if pool:
            row['blueprints'] = sorted(pool)
        if key in result and result[key] != row:
            conflicts.add(key)
        result[key] = row

    for path in sorted((root / 'contracts/contractgenerator').rglob('*.json')):
        for node in walk_nodes(store.read(path)):
            if node.get('_Type_') not in ('Contract', 'CareerContract') or node.get('notForRelease'):
                continue
            if node.get('id'):
                insert(node['id'], (node.get('contractResults') or {}).get('contractResults', []))
    for path in sorted((root / 'missionbroker').rglob('*.json')):
        record = store.read(path)
        value = record['_RecordValue_']
        if not value.get('missionReward') or value.get('notForRelease'):
            continue
        effects = [dict(_Type_='ContractResult_Reward', missionResults=[True], contractReward=value['missionReward'])]
        outcomes = value.get('missionResultReputationRewards') or []
        if outcomes:
            effects.extend(dict(_Type_='ContractResult_LegacyReputation', missionResults=[True],
                                contractResultReputationAmounts=p) for p in outcomes[0]['reputationAmounts'])
        insert(record['_RecordId_'], effects)
    return dict(build_id=recipes['native_provenance']['build']['BuildId'],
                contracts={k: v for k, v in sorted(result.items()) if v and k not in conflicts})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('records', 'localization', 'recipes', 'output'):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    payload = build(args.records, args.localization, json.loads(args.recipes.read_text(encoding='utf8')))
    contracts = payload['contracts']
    print(payload['build_id'], len(contracts), {k: sum(k in item for item in contracts.values())
                                               for k in ('rep', 'base_uec', 'calculated', 'pool', 'blueprints')})
    if not contracts:
        raise ValueError('No contract definitions')
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf8')
