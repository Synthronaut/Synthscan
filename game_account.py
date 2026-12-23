"""Read-only service client, restricted to the locally signed-in character."""
import base64
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlparse

from threading import RLock

ROOT = Path(__file__).resolve().parent
_SCHEMA_LOCK = RLock()
_SCHEMA_CACHE = {}
_LOG_PAIR_LOCK = RLock()
_LOG_PAIR_CACHE = {}
_CHANNEL_LOCK = RLock()
_CHANNEL_CACHE = {}


def _cached_descriptors(schemas_path: Path):
    from google.protobuf import descriptor_pool, message_factory
    from google.protobuf.descriptor_pb2 import FileDescriptorSet
    st = schemas_path.stat()
    key = (str(schemas_path), st.st_mtime_ns, st.st_size)
    with _SCHEMA_LOCK:
        cached = _SCHEMA_CACHE.get(key)
        if cached is not None:
            return cached
        descriptors = {d.name: d for d in FileDescriptorSet.FromString(schemas_path.read_bytes()).file}
        pool = descriptor_pool.DescriptorPool()
        added = set()
        def add(name):
            if name in added:
                return
            d = descriptors[name]
            for dep in d.dependency:
                add(dep)
            pool.AddSerializedFile(d.SerializeToString())
            added.add(name)
        for name in ('sc/external/services/mission_service/v1/api.proto', 'sc/external/services/reputation/v1/api.proto'):
            add(name)
        for optional_proto in ('sc/external/services/ledger/v1/api.proto', 'sc/external/services/blueprint_library/v1/api.proto', 'sc/external/services/entitygraph/v1/api.proto', 'sc/external/services/entitlement/v2/api.proto', 'sc/external/services/entity_document/v1/api.proto', 'sc/external/services/contacts/v1/api.proto', 'sc/external/services/social/v1/api.proto'):
            if optional_proto in descriptors:
                add(optional_proto)
        factory = message_factory.GetMessageClass
        result = (descriptors, pool, factory)
        _SCHEMA_CACHE.clear()
        _SCHEMA_CACHE[key] = result
        return result


def _scan_login_pairs(log_path: Path):
    pattern = re.compile(r'<AccountLoginCharacterStatus_Character>[^\r\n]*?geid (\d+) - accountId (\d+)[^\r\n]*?state STATE_CURRENT')
    st = log_path.stat()
    identity = (st.st_dev, st.st_ino)
    path_key = str(log_path)
    with _LOG_PAIR_LOCK:
        cached = _LOG_PAIR_CACHE.get(path_key)
        if cached and cached['identity'] == identity and cached['size'] <= st.st_size:
            pos = cached['size']
            pairs = list(cached['pairs'])
            if pos == st.st_size and cached['mtime_ns'] == st.st_mtime_ns:
                return pairs
        else:
            pos = 0
            pairs = []
    with log_path.open('rb') as stream:
        if pos > 0:
            stream.seek(max(0, pos - 512))
        chunk = stream.read().decode('utf-8', errors='replace')
    pairs.extend(pattern.findall(chunk))
    with _LOG_PAIR_LOCK:
        _LOG_PAIR_CACHE[path_key] = dict(identity=identity, mtime_ns=st.st_mtime_ns, size=st.st_size, pairs=pairs[-64:])
    return pairs


def _shared_channel(netloc: str):
    import grpc
    with _CHANNEL_LOCK:
        ch = _CHANNEL_CACHE.get(netloc)
        if ch is None:
            ch = grpc.secure_channel(netloc, grpc.ssl_channel_credentials())
            _CHANNEL_CACHE[netloc] = ch
        return ch


class OwnAccount:
    def __init__(self):
        from account_permission import require_account_access
        require_account_access()
        # Load the runtime's compiled grpcio wheel before adding the generated
        # service source directory, which has an incomplete grpc package.
        import grpc  # noqa: F401
        sys.path.insert(0, str(ROOT / 'third_party/python_services'))
        from installation import reference_paths
        paths=reference_paths();game=paths['game']
        cached=json.loads(paths['schema_manifest'].read_text(encoding='utf-8')) if paths['schema_manifest'].exists() else {}
        installed=json.loads((game/'build_manifest.id').read_text())
        if cached.get('build_id') != installed['Data']['BuildId']:
            from community_setup import prepare_reputation
            prepare_reputation(paths)
            cached=json.loads(paths['schema_manifest'].read_text(encoding='utf-8')) if paths['schema_manifest'].exists() else {}
            if cached.get('build_id') != installed['Data']['BuildId']:
                raise ValueError('Game changed; service schemas require refresh')
        config = json.loads((game / 'loginData.json').read_text(encoding='utf-8'))
        endpoint = urlparse(config['star_network']['services_endpoint'])
        if endpoint.scheme != 'https' or not endpoint.hostname.endswith('.cloudimperiumgames.com'):
            raise ValueError('Unexpected service endpoint')
        token = config['auth_token']
        payload = token.split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        if claims.get('exp', 0) <= time.time():
            raise ValueError('Sign-in credential expired')
        pairs = _scan_login_pairs(game / 'Game.log')
        own = next((p for p in reversed(pairs) if p[1] == str(claims.get('account_id'))), None)
        if not own:
            raise ValueError('Own character identity unavailable')
        self.subject = 'urn:sc:global:player:geid:' + own[0]
        self.metadata = (('authorization', 'Bearer ' + token), ('account_id', own[1]), ('player_id', own[0]))
        self._descriptors, self.pool, self.factory = _cached_descriptors(paths['schemas'])
        self._shared = True
        self.channel = _shared_channel(endpoint.netloc)

    def message(self, name):
        return self.factory(self.pool.FindMessageTypeByName(name))()

    def read(self, domain, service, method, request):
        from account_permission import require_account_access
        require_account_access()
        # This allowlist prevents accidental invocation of a mutating RPC.
        if (service, method) not in {
            ('MissionService', 'QueryActiveMissions'),
            ('MissionService', 'QueryMissions'),
            ('ReputationService', 'QueryReputations'),
            ('LedgerService', 'GetFunds'),
            ('BlueprintLibraryService', 'QueryBlueprintEntries'),
            ('EntityGraphService', 'GetInventories'),
            ('EntityGraphService', 'GetInventoriesByHolder'),
            ('EntityGraphService', 'EntityQuery'),
            ('ExternalEntityDocumentService', 'Fetch'),
            ('ContactsService', 'ListContacts'),
            ('ContactsService', 'GetShardInfo'),
            ('SocialService', 'ListGroups'),
        }:
            raise ValueError('Read method not allowed')
        own_geid = self.subject.rsplit(':', 1)[-1]
        own_acct = next((v for k, v in self.metadata if k == 'account_id'), '')
        if service == 'ContactsService':
            if domain != 'contacts':
                raise ValueError('Unexpected contacts service domain')
            if method == 'ListContacts':
                if list(request.target_account_ids) or any(t != 1 for t in request.relationship_types):
                    raise ValueError('Only own friend list lookup is allowed')
            elif method == 'GetShardInfo':
                if (request.account_id <= 0 and request.player_id <= 0) or str(request.account_id) == own_acct or str(request.player_id) == own_geid:
                    raise ValueError('Only friend shard lookup is allowed')
        if service == 'SocialService':
            if domain != 'social' or list(request.filters.types) != [4]:
                raise ValueError('Only own party lookup is allowed')
        if service == 'ExternalEntityDocumentService':
            if domain != 'entity_document':
                raise ValueError('Unexpected entity document service domain')
            own_geid_int = int(self.subject.rsplit(':', 1)[-1])
            allowed_classes = {'player_home_location', 'player_spawn_location'}
            queries = list(request.queries)
            if (
                request.owner_id != own_geid_int
                or not queries
                or any(q.query.entity_id != own_geid_int or getattr(q.query, 'class') not in allowed_classes for q in queries)
            ):
                raise ValueError('Only own-character home and spawn location documents are allowed')
        if service == 'LedgerService' and (domain != 'ledger' or request.ledger_name):
            raise ValueError('Only the authenticated own-wallet lookup is allowed')
        if service == 'BlueprintLibraryService' and domain != 'blueprint_library':
            raise ValueError('Unexpected blueprint service domain')
        if service == 'EntityGraphService':
            if domain != 'entitygraph':
                raise ValueError('Unexpected entitygraph service domain')
            own_geid = self.subject.rsplit(':', 1)[-1]
            if method == 'GetInventories' and request.body.owner_id != own_geid:
                raise ValueError('Only own-character inventory list is allowed')
            if method == 'GetInventoriesByHolder' and str(request.body.holder) != own_geid:
                raise ValueError('Only own-character inventory list is allowed')
            if method == 'EntityQuery':
                q = request.body.query
                pf = q.filter.property_filter
                vals = list(pf.values)
                if (
                    request.body.scope.type != 2
                    or not q.inventory_id.startswith(own_geid + ':')
                    or pf.property != 'owner_id'
                    or pf.operator != 5
                    or len(vals) != 1
                    or vals[0].string_value != own_geid
                ):
                    raise ValueError('Only own-character inventory queries are allowed')
        prefix = 'sc.external.services.' + domain + '.v1.'
        response = self.factory(self.pool.FindMessageTypeByName(prefix + method + 'Response'))
        rpc_timeout = 20 if service == 'EntityGraphService' else 8
        return self.channel.unary_unary('/' + prefix + service + '/' + method,
            request_serializer=lambda v: v.SerializeToString(), response_deserializer=response.FromString)(request, timeout=rpc_timeout, metadata=self.metadata)

    def read_stream(self, domain, service, method, request, version='v2'):
        from account_permission import require_account_access
        require_account_access()
        if (domain, service, method, version) not in {
            ('entitlement', 'ExternalEntitlementService', 'QueryEntitlementsStream', 'v2'),
            ('entitlement', 'ExternalEntitlementService', 'QuerySnapshotsWithEntitlementsStream', 'v2'),
        }:
            raise ValueError('Read stream method not allowed')
        prefix = f'sc.external.services.{domain}.{version}.'
        response = self.factory(self.pool.FindMessageTypeByName(prefix + method + 'Response'))
        stream = self.channel.unary_stream(
            '/' + prefix + service + '/' + method,
            request_serializer=lambda v: v.SerializeToString(),
            response_deserializer=response.FromString,
        )(request, timeout=20, metadata=self.metadata)
        return list(stream)

    def close(self):
        if not getattr(self, '_shared', False):
            self.channel.close()
