"""Exact-identity stock ship reference extraction; no name/variant guessing."""
import math
import hashlib
from pathlib import Path
import xml.etree.ElementTree as ET
from game_records import walk_nodes


def positive(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>0


def _active_hull_parts(xml_root):
    parts = []
    def visit(part):
        if part.get('skippart') == '1':
            return
        if 'damagemax' in part.attrib:
            try:
                val = float(part.get('damagemax', '0'))
                if positive(val):
                    parts.append((part.get('name', ''), val))
            except (TypeError, ValueError):
                pass
        for child in part.findall('./Parts/Part'):
            visit(child)
    for parent in xml_root.findall('Parts'):
        for part in parent.findall('Part'):
            visit(part)
    return parts


def _resource_scu(container):
    cap = container.get('capacity') or {}
    if not isinstance(cap, dict):
        return 0.0
    if positive(cap.get('standardCargoUnits')):
        return float(cap['standardCargoUnits'])
    if positive(cap.get('centiSCU')):
        return float(cap['centiSCU']) / 100.0
    if positive(cap.get('microSCU')):
        return float(cap['microSCU']) / 1_000_000.0
    return 0.0


def extract(store,record,classes,xml_paths):
    raw=record['_RecordValue_'];components=raw.get('Components',[])
    vehicle=next((c for c in components if c.get('_Type_')=='VehicleComponentParams'),{})
    purchase=next((c for c in components if c.get('_Type_')=='SCItemPurchasableParams'),{})
    role=store.text(purchase.get('displayType'))
    # Some source displayType fields incorrectly contain entire descriptions.
    if len(role)>70 or '\n' in role:role=''
    result=dict(role=role,record_id=record['_RecordId_'])
    attach=next((c.get('AttachDef',{}) for c in components if c.get('_Type_')=='SAttachableComponentParams'),{})
    if positive(attach.get('Size')):result['size']=attach['Size']
    reference=str(vehicle.get('vehicleDefinition','')).replace('\\','/').lower().removeprefix('data/')
    xml_path=xml_paths.get(reference)
    mod_name=vehicle.get('modification','')
    from ship_hardpoints import extract as extract_ports, vehicle_xml
    if xml_path and not vehicle.get('maelstromVehicle'):
        try:
            xml=vehicle_xml(xml_path,mod_name)
            parts=_active_hull_parts(xml)
            if parts:
                total_hull=sum(v for _,v in parts)
                if positive(total_hull):result['hull_hp']=round(total_hull,2)
                bodies=[v for n,v in parts if n.lower()=='body']
                if len(bodies)==1 and positive(bodies[0]):result['body_hp']=bodies[0]
        except (OSError,ValueError,ET.ParseError):
            pass
    result['hardpoints']=extract_ports(store,raw,classes,xml_path,mod_name)
    loadout=next((c.get('loadout',{}) for c in components if c.get('_Type_')=='SEntityComponentDefaultLoadoutParams'),{})
    shields=[];unresolved=False;armors=[];qt_tanks=[]
    for node in walk_nodes(loadout):
        if 'itemPortName' not in node:continue
        name=node.get('entityClassName','');port=str(node['itemPortName']).lower()
        ref=node.get('entityClassReference')
        is_shield=name.startswith('SHLD_') or 'shield_generator' in port
        is_armor=name.startswith('ARMR_') or port=='hardpoint_armor'
        is_qtank=name.startswith('QTNK_') or 'quantum_fuel' in port or 'qtnk' in port
        if not (is_shield or is_armor or is_qtank):continue
        try:
            component=store.value(ref) if ref else store.read(classes[name])['_RecordValue_']
        except (OSError,KeyError,ValueError,TypeError):
            if is_shield:unresolved=True
            continue
        for c in component.get('Components',[]):
            if c.get('_Type_')=='SCItemShieldGeneratorParams':
                capacity=c.get('MaxShieldHealth')
                if positive(capacity):shields.append(capacity)
                else:unresolved=True
            if c.get('_Type_')=='SCItemVehicleArmorParams':armors.append(c)
            if c.get('_Type_')=='ResourceContainer':
                incs=[r.get('_RecordName_','') for r in (c.get('inclusiveResources') or []) if isinstance(r,dict)]
                if 'ResourceType.QuantumFuel' in incs or is_qtank:
                    scu=_resource_scu(c)
                    if positive(scu):qt_tanks.append(scu)
        if is_shield and not any(c.get('_Type_')=='SCItemShieldGeneratorParams' for c in component.get('Components',[])):unresolved=True
    if shields and not unresolved:
        result.update(shield_hp=sum(shields),shield_count=len(shields))
    if qt_tanks:
        result.update(quantum_fuel_scu=round(sum(qt_tanks),4),quantum_fuel_tanks=len(qt_tanks))
    if len(armors)==1:
        mult=armors[0].get('damageMultiplier',{}) or {}
        for source,target in [('DamagePhysical','armor_physical'),('DamageEnergy','armor_energy')]:
            value=mult.get(source)
            if positive(value):result[target]=value
        defl=(armors[0].get('armorDeflection') or {}).get('deflectionValue') or {}
        for source,target in [('DamagePhysical','armor_deflection_physical'),('DamageEnergy','armor_deflection_energy')]:
            value=defl.get(source)
            if isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and value>=0:
                result[target]=round(float(value),2)
    return result


def export(store,xml_root,build):
    classes={}
    for folder in ('shieldgenerator','armor','weapon_mounts','turret','weapons','utility','fueltanks'):
        fp=store.root/'libs/foundry/records/entities/scitem/ships'/folder
        if not fp.exists():continue
        for p in fp.rglob('*.json'):
            record=store.read(p);classes[record['_RecordName_'].split('.',1)[-1]]=p
    xml_paths={}
    for p in Path(xml_root).rglob('*.xml'):
        key=p.relative_to(xml_root).as_posix().lower().removeprefix('data/')
        xml_paths[key]=p
    result={}
    for p in (store.root/'libs/foundry/records/entities/spaceships').rglob('*.json'):
        record=store.read(p)
        result[record['_RecordId_']]=extract(store,record,classes,xml_paths)
    return dict(schema=3,build=build,ships=result,xml_hashes={p.relative_to(xml_root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(xml_root).rglob('*.xml')})
