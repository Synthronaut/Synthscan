"""Read-only probe for own character spawn, home residence, warehouse/refinery orders, and notifications.

Strictly scoped to the signed-in user's own geid/account_id; zero credentials persisted;
zero mutating RPCs.
"""
import argparse
import base64
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'third_party/python_services'))
sys.path.insert(0, str(Path(os.environ['TEMP']) / 'SynthScanRpcTools'))

import grpc
from google.protobuf import descriptor_pool, json_format, message_factory
from google.protobuf.descriptor_pb2 import FileDescriptorSet

from account_permission import require_account_access
from installation import reference_paths


def _load_session():
    require_account_access()
    paths = reference_paths()
    game = Path(paths['game'])
    config = json.loads((game / 'loginData.json').read_text(encoding='utf-8'))
    endpoint = urlparse(config['star_network']['services_endpoint'])
    if endpoint.scheme != 'https' or not endpoint.hostname.endswith('.cloudimperiumgames.com'):
        raise ValueError('Refusing unexpected service endpoint')
    token = config['auth_token']
    payload = token.split('.')[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    if claims.get('exp', 0) <= time.time():
        raise ValueError('Existing credential expired')
    log = (game / 'Game.log').read_text(encoding='utf-8', errors='replace')
    chars = re.findall(
        r'<AccountLoginCharacterStatus_Character>[^\r\n]*?geid (\d+) - accountId (\d+)[^\r\n]*?state STATE_CURRENT',
        log,
    )
    own = next((p for p in reversed(chars) if p[1] == str(claims.get('account_id'))), None)
    if not own:
        raise ValueError('Current character not matched in Game.log')
    return paths, endpoint, token, own[0], own[1]


def _build_pool(schemas_path: Path):
    descriptors = {d.name: d for d in FileDescriptorSet.FromString(schemas_path.read_bytes()).file}
    pool = descriptor_pool.DescriptorPool()
    added = set()

    def add(name: str):
        if name in added or name not in descriptors:
            return
        d = descriptors[name]
        for dep in d.dependency:
            add(dep)
        pool.AddSerializedFile(d.SerializeToString())
        added.add(name)

    for proto in (
        'sc/external/services/entity_document/v1/api.proto',
        'sc/external/services/entitygraph/v1/api.proto',
        'sc/external/services/notifications/v1/api.proto',
    ):
        add(proto)
    return pool


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-raw', action='store_true')
    args = parser.parse_args()
    paths, endpoint, token, own_geid, own_acct = _load_session()
    pool = _build_pool(Path(paths['schemas']))
    metadata = (('authorization', 'Bearer ' + token), ('account_id', own_acct), ('player_id', own_geid))
    report = {'own_geid_suffix': own_geid[-4:], 'mutating_calls': 0}

    with grpc.secure_channel(endpoint.netloc, grpc.ssl_channel_credentials()) as channel:
        # 1. ExternalEntityDocumentService.Fetch
        doc_prefix = 'sc.external.services.entity_document.v1.'
        FetchReq = message_factory.GetMessageClass(pool.FindMessageTypeByName(doc_prefix + 'FetchRequest'))
        FetchResp = message_factory.GetMessageClass(pool.FindMessageTypeByName(doc_prefix + 'FetchResponse'))
        doc_call = channel.unary_unary(
            '/' + doc_prefix + 'ExternalEntityDocumentService/Fetch',
            request_serializer=lambda v: v.SerializeToString(),
            response_deserializer=FetchResp.FromString,
        )
        doc_results = {}
        for cls_name in ('player_home_location', 'player_spawn_location', 'player_warehouse_order', 'player_tutorial'):
            req = FetchReq()
            req.owner_id = int(own_geid)
            q = req.queries.add()
            q.query.entity_id = int(own_geid)
            setattr(q.query, 'class', cls_name)
            try:
                resp = doc_call(req, timeout=12, metadata=metadata)
                docs = [json_format.MessageToDict(d, preserving_proto_field_name=True) for d in resp.documents]
                doc_results[cls_name] = {'status': 'OK', 'count': len(docs), 'documents': docs}
            except grpc.RpcError as exc:
                doc_results[cls_name] = {'status': exc.code().name, 'details': exc.details()}
        report['entity_documents'] = doc_results

        # 2. EntityGraphService.GetInventories + EntityQuery on player node
        eg_prefix = 'sc.external.services.entitygraph.v1.'
        InvReq = message_factory.GetMessageClass(pool.FindMessageTypeByName(eg_prefix + 'GetInventoriesRequest'))
        InvResp = message_factory.GetMessageClass(pool.FindMessageTypeByName(eg_prefix + 'GetInventoriesResponse'))
        inv_call = channel.unary_unary(
            '/' + eg_prefix + 'EntityGraphService/GetInventories',
            request_serializer=lambda v: v.SerializeToString(),
            response_deserializer=InvResp.FromString,
        )
        try:
            ireq = InvReq()
            ireq.body.owner_id = own_geid
            iresp = inv_call(ireq, timeout=15, metadata=metadata)
            idict = json_format.MessageToDict(iresp, preserving_proto_field_name=True)
            invs = (idict.get('body') or {}).get('inventories') or []
            report['inventories'] = {
                'status': 'OK',
                'count': len(invs),
                'sample': [
                    (nd.get('properties') or {}).get('inventory_properties')
                    for nd in invs[:10]
                ],
            }
        except grpc.RpcError as exc:
            report['inventories'] = {'status': exc.code().name, 'details': exc.details()}

        # Check player entity snapshot in EntityGraphService
        EqReq = message_factory.GetMessageClass(pool.FindMessageTypeByName(eg_prefix + 'EntityQueryRequest'))
        EqResp = message_factory.GetMessageClass(pool.FindMessageTypeByName(eg_prefix + 'EntityQueryResponse'))
        eq_call = channel.unary_unary(
            '/' + eg_prefix + 'EntityGraphService/EntityQuery',
            request_serializer=lambda v: v.SerializeToString(),
            response_deserializer=EqResp.FromString,
        )
        eq_results = {}
        for scope_name, scope_val in (('GLOBAL', 2), ('SHARD', 1)):
            try:
                ereq = EqReq()
                ereq.body.scope.type = scope_val
                pf = ereq.body.query.filter.property_filter
                pf.property = 'geid'
                pf.operator = 5  # EQUAL
                v = pf.values.add()
                v.unsigned_bigint_value = int(own_geid)
                ereq.body.query.pagination.first = 5
                ereq.body.query.projection.snapshots = True
                eresp = eq_call(ereq, timeout=15, metadata=metadata)
                edict = json_format.MessageToDict(eresp, preserving_proto_field_name=True)
                snaps = (edict.get('body') or {}).get('snapshots') or []
                nodes = (((edict.get('body') or {}).get('results') or {}).get('nodes')) or []
                eq_results[scope_name] = {
                    'status': 'OK',
                    'nodes': len(nodes),
                    'snapshots': len(snaps),
                    'name_crcs': [int(var.get('name_crc') or 0) for s in snaps for var in (s.get('variables') or [])],
                    'snapshots_raw': snaps if args.include_raw else [{'entity_id': s.get('entity_id'), 'vars': [(v.get('name_crc'), len(v.get('snapshot') or '')) for v in (s.get('variables') or [])]} for s in snaps],
                }
            except grpc.RpcError as exc:
                eq_results[scope_name] = {'status': exc.code().name, 'details': exc.details()}
        report['player_entity_query'] = eq_results

        # 3. NotificationsService.Find
        n_prefix = 'sc.external.services.notifications.v1.'
        NReq = message_factory.GetMessageClass(pool.FindMessageTypeByName(n_prefix + 'FindRequest'))
        NResp = message_factory.GetMessageClass(pool.FindMessageTypeByName(n_prefix + 'FindResponse'))
        n_call = channel.unary_unary(
            '/' + n_prefix + 'NotificationsService/Find',
            request_serializer=lambda v: v.SerializeToString(),
            response_deserializer=NResp.FromString,
        )
        try:
            nreq = NReq()
            nreq.query.pagination.first = 25
            nresp = n_call(nreq, timeout=12, metadata=metadata)
            ndict = json_format.MessageToDict(nresp, preserving_proto_field_name=True)
            report['notifications'] = {
                'status': 'OK',
                'count': len(ndict.get('results') or []),
                'results': ndict.get('results') or [],
            }
        except grpc.RpcError as exc:
            report['notifications'] = {'status': exc.code().name, 'details': exc.details()}

    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
