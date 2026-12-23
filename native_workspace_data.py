"""Export verified references for the native UI; preserve legacy player records."""
import hashlib,json,re,shutil,time
from pathlib import Path
from refinery_orders import atomic_json

ROOT=Path(__file__).resolve().parent
PLAYER_FILES=['inventory.json','blueprints_library.json','blueprints_favorites.json','crafting_recipes.json',
              'fabricator_scan_inbox.json','refinery_orders.json','shard_history.json','server_log.json','mining_loadout.json']

def migrate(data_dir,root=ROOT):
    """Copy once into an isolated profile. Never modify/overwrite the originals."""
    data_dir=Path(data_dir);data_dir.mkdir(parents=True,exist_ok=True)
    from installation import RELEASE
    if RELEASE and Path(root)==ROOT:return dict(schema=1,files={},ownership='Fresh local profile; no automatic import')
    report_path=data_dir/'legacy_import.json'
    if report_path.exists():return json.loads(report_path.read_text(encoding='utf-8'))
    legacy=data_dir/'legacy';legacy.mkdir(exist_ok=True)
    records={}
    for name in PLAYER_FILES:
        source=Path(root)/name
        if not source.exists():continue
        raw=source.read_bytes();json.loads(raw.decode('utf-8'))
        target=legacy/name
        if target.exists() and target.read_bytes()!=raw:raise ValueError('Import destination differs: '+name)
        if not target.exists():shutil.copy2(source,target)
        records[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
        # The bridge owns these migrated histories. Other records stay a reviewed import.
        if name in ('shard_history.json','server_log.json','fabricator_scan_inbox.json') and not (data_dir/name).exists():
            shutil.copy2(source,data_dir/name)
    report=dict(schema=1,imported_at=time.time(),source=str(root),files=records,
                ownership='Legacy ownership retained for review; no pre-wipe unlock is silently granted',
                cargo='Legacy cargo retained separately; refinery completion never credits cargo')
    atomic_json(report_path,report)
    return report

def library_export(destination,game=None,catalog=None,extra_rows=()):
    from directory_audit import display_name,validate
    from crafting_catalog import get_catalog
    from game_library import get_game_library
    from item_directory import source_lines,is_component
    c,g=catalog or get_catalog(),game or get_game_library()
    build=g.data['provenance'].get('build') or {}
    catalog_label='\n\nCatalog: '+str(build.get('Branch','unknown patch'))+' · build '+str(build.get('RequestedP4ChangeNum','unknown'))
    by_item={}
    material_uses={}
    baseline=json.loads((ROOT/'data/crafting_catalog.json').read_text(encoding='utf-8'))['blueprints']
    baseline_indices={bp['id']:(index,bp['name']) for index,bp in enumerate(baseline)}
    def finder_blueprints(linked):
        result=[]
        for bp in linked:
            index,reference_name=baseline_indices.get(bp['id'],(-1,''))
            result.append(dict(name=bp['name'],reference_index=index,reference_name=reference_name,
                known_from_start=bp.get('known_from_start',False),recipe_verified=bp.get('native_verified',False),
                materials=[dict(material=s['material'],amount=s['amount'],unit=s['unit'],min_quality=s['min_quality']) for s in bp['slots']],
                missions=[dict(title=m.get('title','Unknown'),faction=m.get('faction',''),system=m.get('system',''),standing=m.get('standing','')) for m in c.sources(bp)],
                unlock_source=bp.get('unlock_source','Older bundled reference')))
        return result
    for blueprint in c.items:
        if not display_name(blueprint.get('name')):continue
        if blueprint.get('item_id'):by_item.setdefault(blueprint['item_id'],[]).append(blueprint)
        for slot in blueprint['slots']:material_uses.setdefault(slot['material'],set()).add(blueprint['name'])
    rows=[]
    public_blueprints=[b for b in c.items if display_name(b.get('name'))]
    excluded=[dict(id=b.get('id'),reason='Unresolved blueprint display name',native_tag=b.get('native_tag','')) for b in c.items if not display_name(b.get('name'))]
    from game_records import MANUFACTURER_NAMES
    for e in g.entries:
        if e.get('internal') or not display_name(e.get('name')):continue
        icon=g.image_path(e)
        linked=by_item.get(e['id'],[])
        mfg = e.get('manufacturer', '')
        mfg_full = MANUFACTURER_NAMES.get(mfg.upper(), '')
        mfg_search = f"{mfg_full} {mfg}" if mfg_full and mfg_full not in mfg else mfg
        mfg_label = mfg if (mfg_full and mfg_full in mfg) else (f"{mfg_full} ({mfg})" if mfg_full and mfg else (mfg_full or mfg))
        details=f"{e['name']}\n{e['category']} · {e['type']}{(' · ' + mfg_label) if mfg_label else ''}\n\nCRAFTING & BLUEPRINTS\n"
        if not linked:details+='No linked creation blueprint in this catalog. This does not prove the item cannot be crafted.\n'
        for blueprint in linked:
            details+=f"\n{blueprint['name']} — blueprint\nRecipe: {blueprint.get('recipe_source','Reference table')}\n"
            details+='\n'.join(source_lines(blueprint,c))+'\n'
            details+='Search this name with Type = Blueprint to see ingredients and reward-pool details.\n'
        details+=f"\nDESCRIPTION\n{e.get('description') or 'No localized description in this record.'}\n\nGame record: {e['id']}\nGame-file presence alone does not guarantee availability."
        if e['kind']=='Material':
            uses=sorted(material_uses.get(e['name'],[]))
            details+='\n\nUsed to craft:\n'+'\n'.join(uses)
        patch_notes={
            'model-k2 rifle':('ASD Model-K2 Rifle · Star Citizen 5.0 weapon. The rifle is found in the world; batteries are sold at shops. The 40-cap battery is listed separately in this Finder with current UEX purchase locations.', 'Model K2 DMR Nyx 5.0'),
            'verdict lmg':('Kastak Arms Verdict LMG · Star Citizen 5.0 weapon. The weapon is found in the world; batteries are sold at shops.', 'Verdict LMG battery 5.0'),
            'hellion pistol':('Kastak Arms Hellion plasma pistol · Star Citizen 5.0 weapon. The weapon is found in the world; its ammunition is sold at shops.', 'Hellion plasma pistol 5.0'),
        }
        patch_note=patch_notes.get(e['name'].casefold())
        if patch_note:details+='\n\n5.0 ACQUISITION\n'+patch_note[0]+'\n'
        search_parts = [e['name'], e['category'], e['type'], mfg_search, *(patch_note[1].split() if patch_note else []), *[m.get(k, '') for b in linked for m in c.sources(b) for k in ('title', 'faction', 'system')]]
        if 'hellion' in e['name'].casefold():
            search_parts.append('helion')
        rows.append(dict(id=e['id'],item_id=e['id'] if e['kind']=='Item' else '',name=e['name'],kind='Component' if is_component(e) else e['kind'],category=e['category'],detail=details+catalog_label,icon=str(icon) if icon else '',
                         finder_blueprints=finder_blueprints(linked),item_type=e.get('type',''),item_record=e.get('record',''),weapon_stats=e.get('weapon_stats',{}),
                         search=' '.join(search_parts)))
    game_by_id={e['id']:e for e in g.entries}
    for b in public_blueprints:
        details=f"{b['name']}\n{b['category']} · {b['type']} · Size {b.get('size','?')} · Grade {b.get('grade','?')}\n\nBLUEPRINT UNLOCK SOURCES\n"
        details+='\n'.join(source_lines(b,c,briefings=True))+'\n'
        details+=f"\nCRAFTING RECIPE\nCraft time: {b['seconds']:g} seconds\nRecipe: {b.get('recipe_source','Reference table')}\n"
        for slot in b['slots']:
            details+=f"\n{slot['name']}: {slot['amount']:g} {slot['unit']} {slot['material']} · minimum Q{slot['min_quality']}\n"
            for effect in slot['effects']:
                details+=f"  Affects {effect['stat']} · {effect.get('better','unknown')} is better"
                if 'at_min' in effect:details+=f" · {effect['at_min']:g} at Q{effect['quality_min']} → {effect['at_max']:g} at Q{effect['quality_max']}"
                details+='\n'
        details+='\nDESCRIPTION\n'+b.get('description','')+'\n'
        image=g.image_path(g.resolve(b.get('item_id','')))
        rows.append(dict(id=b['id'],item_id=b.get('item_id',''),name=b['name'],kind='Blueprint',category=b['category'],detail=details+catalog_label,icon=str(image) if image else '',
                         finder_blueprints=finder_blueprints([b]),item_type=b.get('type',''),item_record=game_by_id.get(b.get('item_id'),{}).get('record',''),weapon_stats=game_by_id.get(b.get('item_id'),{}).get('weapon_stats',{}),
                         search=c.search_text.get(b['id'],b['name'])))
    for row in extra_rows:
        if display_name(row.get('name')):rows.append(row)
        else:excluded.append(dict(id=row.get('id'),reason='Unresolved external display name'))
    current_version=str(g.data.get('provenance',{}).get('build',{}).get('Version') or '')
    current_match=re.match(r'^(\d+\.\d+)',current_version)
    current_patch=current_match.group(1) if current_match else ''
    wikelo_meta=json.loads((ROOT/'data'/'wikelo_data.json').read_text(encoding='utf-8')).get('meta',{})
    wikelo_patch=str(wikelo_meta.get('current_patch') or '')
    wikelo_match=re.match(r'^(\d+\.\d+)',wikelo_patch)
    wikelo_current=bool(current_patch and wikelo_match and wikelo_match.group(1)==current_patch)
    if wikelo_current:
        try:
            import sys
            sys.path.insert(0, str(ROOT))
            from tools.populate_all_wikelo_items import ALL_WIKELO_ROWS
            for w in ALL_WIKELO_ROWS:rows.append(dict(w))
        except Exception:
            pass

    # Ship acquisition channels are a separate index from the installed item
    # records. Merge in its current Wikelo and Executive Hangar entries so a
    # reward remains searchable even when its special variant has no shop UUID.
    ship_index=ROOT/'data'/'ship_catalog.json'
    if ship_index.exists():
        try:
            ships=json.loads(ship_index.read_text(encoding='utf-8')).get('ships',[])
            known={str(row.get('name','')).casefold() for row in rows}
            for ship in ships:
                channel=ship.get('channel')
                if channel not in ('wikelo','exec_hangar'):continue
                name=str(ship.get('name') or '').strip()
                if channel=='wikelo' and not wikelo_current and name not in {
                    'Aegis Tiburon Wikelo War Special','Drake Pitbull Wikelo Sneak Special',
                    'Drake Ironclad Wikelo Work Special','Drake Ironclad Assault Wikelo War Special',
                    'MISC Starlite Wikelo Work Special'}:continue
                if not name or name.casefold() in known:continue
                is_wikelo=channel=='wikelo'
                source=str(ship.get('channel_label') or ('Wikelo Emporium' if is_wikelo else 'Executive Hangar'))
                recipe=str(ship.get('recipe') or '').strip()
                detail=f"{name}\nShip · {source}\n\nACQUISITION\n"
                if is_wikelo:
                    detail+='5.0 Wikelo Emporium ship reward. Accept the matching contract and hand in the listed items at a Wikelo Emporium freight elevator.\n'
                    if recipe:detail+='\nTurn-in requirements: '+recipe+'\n'
                    detail+='\nContracts and stock can change by patch; confirm the active contract at Wikelo before committing items.\n'
                else:
                    detail+='PYAM Executive Hangar reward pool. The 5.0 release added Origin M80 to this pool.\n'
                    detail+='\nCommunity-documented vault access requires Comp-Boards 1–7 and a hangar state with at least one green indicator and no red indicators. Check the live indicators before spending time on a run.\n'
                detail+='\nSource: SynthScan earnable-ship catalog; Star Citizen 5.0 data and current patch references.'
                row_id='acquisition-'+re.sub(r'[^a-z0-9]+','-',name.casefold()).strip('-')
                rows.append(dict(id=row_id,item_id='',name=name,kind='Ship',category='Wikelo Barter Ships' if is_wikelo else 'Executive Hangar Rewards',
                    manufacturer=str(ship.get('company') or ''),detail=detail,icon='',search=' '.join((name,source,recipe,'Wikelo Emporium Wikelo barter turn in contract hand-in ship reward' if is_wikelo else 'PYAM Executive Hangar Contested Zone M80 comp boards compboards 1 2 3 4 5 6 7')).strip()))
                known.add(name.casefold())
        except (OSError,ValueError,TypeError,AttributeError):
            pass

    # Recco Battaglia's three repeatable Prestige contracts award Alliance
    # ships. Keep the rank gate and contract name together in each searchable
    # record; the ship is the reward for completing the contract, not the rank.
    recco_rewards=[
        ('Drake Golem Alliance','10,800','Prestige 1','Extra Special Job','Drake Golem'),
        ('MISC Prospector Alliance','30,000','Prestige 2','Scan with a Prospector Payout','MISC Prospector'),
        ('ARGO MOLE Alliance','69,600','Prestige 3','Mining and MOLE','ARGO MOLE'),
    ]
    m80_name='Origin M80 (Executive Hangar Reward)'
    rows.append(dict(id='acquisition-origin-m80-executive-hangar-reward',item_id='',name=m80_name,kind='Ship',category='Executive Hangar Rewards',
        manufacturer='Origin Jumpworks',detail=(
            'Origin M80\nShip · Executive Hangar reward pool\n\nACQUISITION\n'
            'Added to the Executive Hangar reward pool in Star Citizen 5.0. Complete a Contested Zone run and unlock the executive hangar to claim a ship from the reward pool.\n'
            'The current community guide documents collecting Comp-Boards 1–7 and inserting them only when at least one status light is green and none are red. Check the live indicators before spending time on a run.\n\n'
            'Source: Star Citizen 5.0 LIVE notes; https://starcitizen.tools/Guide:Executive_Hangars'),icon='',
        search='Origin M80 M80 Executive Hangar reward Contested Zone PYAM comp board compboard 1 2 3 4 5 6 7'))
    for name,rep,rank,contract,base in recco_rewards:
        detail=(f'{name}\nShip · Recco Battaglia Alliance reward\n\nACQUISITION\n'
            f'Location: Recco Battaglia, Levski (Nyx). Current reputation-track reference maps {rank} to {rep} Battaglia reputation; then complete the separate contract “{contract}”.\n'
            'The ship is awarded by the contract and sent to the player’s home location; reaching the reputation threshold alone does not grant it. Rank thresholds are a guide mapping and should be checked against the live contract board.\n\n'
            'Source: 5.0.0-LIVE.13468618 mission data mirror and https://subliminal.gg/factions/recco-battaglia')
        rows.append(dict(id='recco-'+re.sub(r'[^a-z0-9]+','-',name.casefold()).strip('-'),item_id='',name=name,kind='Ship',category='Recco Battaglia Rewards',
            manufacturer=base.split(' ',1)[0],detail=detail,icon='',search=f'{name} {base} Recco Battaglia Nyx Levski Alliance Prestige {rep} {contract} ship mission reward'))
    rows.append(dict(id='location-nyx-i',item_id='',name='Nyx I',kind='Location',category='Nyx / Settlements',manufacturer='',icon='',
        detail=('Nyx I\nPlanet · Nyx system\n\nLOCATION GUIDE\n'
            'The first planet in the Nyx system, added in Star Citizen 5.0. Levski is the established landing hub; new Starchitect points of interest and local contracts are spread across the planet. Their combinations and mission destinations are generated, so use the active contract marker for the exact destination.\n\n'
            '5.0 adds Kopion, Marok and Quasi Grazer variants, plus Gatala Fungi, Lumborb Pods, Pouchweed, Bluemoon Fungus, Heart of the Woods, Pingala Seeds and Sunset Berries. Surface minables use rebuilt Nyx I geology.\n\n'
            'Source: Star Citizen 5.0 release notes.'),
        search='Nyx I Nyx system planet Levski settlements Starchitect POI local contracts Kopion Marok Quasi Grazer Gatala Fungi Lumborb Pods Pouchweed Bluemoon Fungus Heart of the Woods Pingala Seeds Sunset Berries mining 5.0'))
    from finder_categories import enrich
    enrich(rows,g.data.get('ship_reference',{}))
    rows.sort(key=lambda e:(e['name'].casefold(),e['id']))
    atomic_json(destination,dict(schema=2,build=g.data['provenance'].get('build'),rows=rows,audit=validate(rows),excluded_records=excluded))
    return len(rows)

def plan_rows(targets,system='All',family='Ship'):
    from mining_planner import get_mining_planner
    planner=get_mining_planner();rows=[]
    for candidate in planner.candidates(targets,system=system,family=family):
        loc=candidate['location']
        details=f"{loc['name']} · {loc['system']} · {candidate['family']}\n\nConfigured preset weights; these are not measured live spawn rates.\n"
        for material,stats in candidate['matches'].items():
            details+=f"\n{material}: primary in {stats['primary_share']:.1%} of configured deposits; present in {stats['containing_share']:.1%}.\n"
        details+='\nRock compositions and secondaries:\n'
        for comp in planner.relevant_compositions(candidate):
            details+=f"\n{comp['name']} · configured weight {comp['weight']:.1%}\n"
            for part in comp['parts']:
                if part['probability']>0:details+=f"  {part['material']}: up to {part['max_percent']:g}% · quality scale {part['quality_scale']:g} · occurrence {part['probability']:g}\n"
        rows.append(dict(id=loc['id']+candidate['family'],name=loc['name'],category=loc['system'],kind=f"{candidate['score']:.1%} primary",detail=details,icon=''))
    return rows
