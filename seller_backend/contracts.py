"""Local-only contract validation. This module never authorizes or sends a request.

Operation policies must separately establish tenant ownership, permissions,
quotas and durable mutation handling before using a prepared request.
"""
from copy import deepcopy
from dataclasses import dataclass
import json
import logging
import re
from urllib.parse import quote

from jsonschema import Draft4Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4


class ContractError(ValueError):
    """Invalid contract or input; messages intentionally omit caller values."""


def _bounded(value, limit=1_000_000):
    try:
        encoded = json.dumps(value, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError):
        raise ContractError('JSON-compatible finite input required') from None
    if len(encoded) > limit:
        raise ContractError('Contract input size limit exceeded')
    stack = [(value, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > 48:
            raise ContractError('Contract input nesting limit exceeded')
        if isinstance(node, dict):
            if any(not isinstance(key, str) for key in node):
                raise ContractError('String object keys required')
            stack.extend((item, depth + 1) for item in node.values())
        elif isinstance(node, list):
            stack.extend((item, depth + 1) for item in node)


def _normalize(node, *, mapping=False):
    """Normalize schema keywords without interpreting property names as keywords.

    Named maps (properties/definitions/components schemas/etc.) and literal JSON
    examples/defaults/enums are not schemas. In particular an `id`, `nullable`,
    or `$ref` property must survive unchanged.
    """
    if isinstance(node, list):
        return [_normalize(item) for item in node]
    if not isinstance(node, dict):
        return node
    if mapping:
        return {key: _normalize(value) for key, value in node.items()}
    if '$ref' in node and (not isinstance(node['$ref'], str) or not node['$ref'].startswith('#/')):
        raise ContractError('Only local contract references are supported')
    named_maps = {'properties', 'patternProperties', 'definitions', '$defs',
                  'schemas', 'parameters', 'responses', 'headers', 'paths',
                  'content', 'securitySchemes', 'requestBodies', 'links', 'callbacks'}
    literals = {'enum', 'const', 'default', 'example', 'examples'}
    result = {}
    for key, value in node.items():
        if key in {'$id', '$schema'} or (key == 'id' and isinstance(value, str)):
            continue
        if key in literals:
            result[key] = deepcopy(value)
        else:
            result[key] = _normalize(value, mapping=key in named_maps)
    # Some published provider models contain a required name whose casing does
    # not match its sole property (for example LocationExpressionIdFilter vs
    # locationExpressionIdFilter). JSON member names are case-sensitive, so
    # repair only an unambiguous case-fold match and preserve all other names.
    if isinstance(result.get('properties'), dict) and isinstance(result.get('required'), list):
        properties = result['properties']
        folded = {}
        for name in properties:
            folded.setdefault(name.casefold(), []).append(name)
        result['required'] = [
            folded[name.casefold()][0]
            if isinstance(name, str) and name not in properties
            and len(folded.get(name.casefold(), ())) == 1 else name
            for name in result['required']
        ]
    if result.pop('nullable', False) or result.pop('x-nullable', False):
        return {'anyOf': [result, {'type': 'null'}]}
    return result


@dataclass(frozen=True)
class PreparedRequest:
    method: str
    path: str
    query: tuple
    body: object
    content_type: str | None
    headers: tuple = ()


class OperationContract:
    """Validate one exact method/path selected by a backend-owned catalog."""

    def __init__(self, document, method, path, allow_deprecated=False):
        if not isinstance(document, dict) or not (document.get('swagger') == '2.0' or str(document.get('openapi', '')).startswith('3.0.')):
            raise ContractError('Supported Swagger 2 or OpenAPI 3.0 contract required')
        self.document = _normalize(deepcopy(document))
        self.method = method.upper()
        self.path = path
        if not path.startswith('/') or '?' in path or '#' in path:
            raise ContractError('Invalid contract route')
        try:
            route = self.document['paths'][path]
            self.operation = route[method.lower()]
        except KeyError:
            raise ContractError('Operation absent from pinned contract') from None
        # A model-level `deprecated` flag blocks the operation by default.
        # Catalog-selected operations may opt in explicitly with
        # `allow_deprecated` — used only where the operation is deliberately
        # registered and no newer replacement exists (329 group B: the four
        # Orders v0 PII reads, whose 2026-01-01 model has no equivalent).
        if self.operation.get('deprecated') and not allow_deprecated:
            raise ContractError('Deprecated operation is outside rollout')
        self.parameters = {}
        for item in route.get('parameters', []) + self.operation.get('parameters', []):
            item = self._resolve(item)
            if item.get('in') not in {'path', 'query', 'header', 'body'}:
                raise ContractError('Unsupported parameter location')
            self.parameters[(item['in'], item['name'])] = item
        self.registry = Registry().with_resource(
            'urn:amazon:pinned-contract', Resource(self.document, DRAFT4))

    def _resolve(self, node):
        seen = set()
        while '$ref' in node:
            ref = node['$ref']
            if ref in seen:
                raise ContractError('Cyclic parameter reference')
            seen.add(ref)
            node = self.document
            try:
                for part in ref[2:].split('/'):
                    node = node[part.replace('~1', '/').replace('~0', '~')]
            except (KeyError, TypeError):
                raise ContractError('Unresolved local contract reference') from None
        return node

    def _validate(self, schema, value):
        # Embed the schema in the source root so fragment refs retain their base.
        root = dict(self.document)
        root['x-runtime-input'] = schema
        registry = Registry().with_resource('urn:amazon:input', Resource(root, DRAFT4))
        validator = Draft4Validator({'$ref': 'urn:amazon:input#/x-runtime-input'},
                                   registry=registry, format_checker=FormatChecker())
        try:
            error = next(validator.iter_errors(value), None)
        except Exception:
            raise ContractError('Unsupported or invalid contract schema') from None
        if error is not None:
            # Diagnostic only: log field/schema names, never values. For
            # 'required' errors the message names only the missing field;
            # for every other validator the message may embed the offending
            # value, so it is never logged.
            validator_name = error.validator
            json_path = '.'.join(str(part) for part in error.absolute_path)
            schema_path = '.'.join(str(part) for part in error.absolute_schema_path)
            _operation = self.operation.get('operationId') or 'unknown'
            if validator_name == 'required':
                logging.getLogger(__name__).warning(
                    'contract_validation_failed operation=%s validator=%s path=%s schema_path=%s message=%s',
                    _operation, validator_name, json_path, schema_path, error.message)
            else:
                logging.getLogger(__name__).warning(
                    'contract_validation_failed operation=%s validator=%s path=%s schema_path=%s',
                    _operation, validator_name, json_path, schema_path)
            raise ContractError('Input does not satisfy pinned contract')

    def prepare(self, *, path_parameters=None, query=None, body=None, content_type=None, headers=None, injected_headers=()):
        path_parameters = {} if path_parameters is None else path_parameters
        query = {} if query is None else query
        headers = {} if headers is None else headers
        _bounded({'path': path_parameters, 'query': query, 'body': body, 'headers': headers})
        header_pairs = []
        injected_headers = {name.lower() for name in injected_headers}
        route = self.path
        pairs = []
        for location, values in [('path', path_parameters), ('query', query), ('header', headers)]:
            if not isinstance(values, dict):
                raise ContractError('Parameter objects required')
            declared = {name: spec for (where, name), spec in self.parameters.items()
                        if where == location}
            if set(values) - declared.keys():
                raise ContractError('Unknown operation parameter: ' + ','.join(sorted(set(values) - declared.keys())))
            for name, spec in declared.items():
                if location == 'header' and name.lower() in injected_headers:
                    if name in values:
                        raise ContractError('Backend-owned header cannot be supplied')
                    continue
                if name not in values:
                    if spec.get('required') or location == 'path':
                        raise ContractError('Required operation parameter missing: ' + location + '.' + name)
                    continue
                value = values[name]
                if 'content' in spec or spec.get('allowReserved') or spec.get('allowEmptyValue'):
                    raise ContractError('Unsupported parameter serialization')
                self._validate(spec.get('schema', spec), value)
                if location == 'path':
                    if spec.get('style', 'simple') != 'simple' or spec.get('explode', False):
                        raise ContractError('Unsupported path serialization')
                    if isinstance(value, (dict, list, bool)) or value is None:
                        raise ContractError('Scalar path parameter required')
                    text = str(value)
                    if not text or text in {'.', '..'} or re.search(r'[/\\%?#\x00-\x20\x7f]', text):
                        raise ContractError('Unsafe path parameter')
                    route = route.replace('{' + name + '}', quote(text, safe=''))
                elif location == 'header':
                    if name.lower() in {'authorization', 'host', 'content-length', 'transfer-encoding', 'connection', 'cookie'}:
                        raise ContractError('Reserved header')
                    if spec.get('style', 'simple') != 'simple' or spec.get('explode', False) or spec.get('collectionFormat', 'csv') != 'csv':
                        raise ContractError('Unsupported header serialization')
                    items = value if isinstance(value, list) else [value]
                    if any(isinstance(item, (dict, list)) or item is None for item in items):
                        raise ContractError('Scalar header items required')
                    text = ','.join(str(item).lower() if isinstance(item, bool) else str(item) for item in items)
                    if re.search(r'[\x00-\x1f\x7f]', text) or not re.fullmatch(r'[!#$%&\'*+.^_`|~0-9A-Za-z-]+', name):
                        raise ContractError('Unsafe header')
                    header_pairs.append((name, text))
                else:
                    if isinstance(value, dict) or value is None:
                        raise ContractError('Unsupported query serialization')
                    items = value if isinstance(value, list) else [value]
                    if any(isinstance(item, (dict, list)) or item is None for item in items):
                        raise ContractError('Scalar query items required')
                    items = [str(item).lower() if isinstance(item, bool) else str(item) for item in items]
                    form = spec.get('collectionFormat', 'csv')
                    if 'openapi' in self.document:
                        if spec.get('style', 'form') != 'form':
                            raise ContractError('Unsupported query style')
                        form = 'multi' if spec.get('explode', True) else 'csv'
                    separators = {'csv': ',', 'ssv': ' ', 'tsv': '\t', 'pipes': '|'}
                    if form == 'multi':
                        pairs.extend((name, item) for item in items)
                    elif form in separators:
                        pairs.append((name, separators[form].join(items)))
                    else:
                        raise ContractError('Unsupported query collection format')
        if re.search(r'[{}]', route):
            raise ContractError('Unresolved path parameter')
        body_specs = [v for (where, _), v in self.parameters.items() if where == 'body']
        request = self._resolve(self.operation.get('requestBody', {}))
        schema = None
        required = False
        if request:
            content = request.get('content', {})
            if content_type is None and len(content) == 1:
                content_type = next(iter(content))
            if content_type not in content or 'json' not in content_type:
                raise ContractError('Supported JSON content type required')
            schema = content[content_type]['schema']
            required = request.get('required', False)
        elif body_specs:
            if len(body_specs) != 1:
                raise ContractError('Ambiguous body contract')
            schema = body_specs[0]['schema']
            required = body_specs[0].get('required', False)
            allowed = self.operation.get('consumes', self.document.get('consumes', ['application/json']))
            content_type = content_type or 'application/json'
            if content_type not in allowed or 'json' not in content_type:
                raise ContractError('Supported JSON content type required')
        if body is None and required:
            raise ContractError('Request body required')
        if body is not None:
            if schema is None:
                raise ContractError('Unexpected request body')
            self._validate(schema, body)
        if len(route.encode('utf-8')) + sum(len(name.encode('utf-8')) + len(value.encode('utf-8')) for name, value in pairs) > 32_768:
            raise ContractError('Request URI size limit exceeded')
        if sum(len(name) + len(value.encode('utf-8')) for name, value in header_pairs) > 16_384:
            raise ContractError('Request header size limit exceeded')
        if schema is None and content_type is not None:
            raise ContractError('Unexpected request content type')
        return PreparedRequest(self.method, route, tuple(pairs), deepcopy(body), content_type, tuple(header_pairs))

    def validate_response(self, value, status=None, content_type=None):
        """Validate a decoded JSON response without resolving remote resources.

        When a transport omits status, use the sole distinct success schema only.
        Ambiguous success schemas must be accompanied by the actual HTTP status.
        """
        _bounded(value, limit=8_000_000)
        responses = self.operation.get('responses', {})
        if status is not None:
            response = responses.get(str(status), responses.get('default'))
            candidates = [] if response is None else [response]
        else:
            candidates = [v for k, v in responses.items() if str(k).startswith('2')]
        if not candidates:
            raise ContractError('Response status absent from pinned contract')
        schemas = []
        for candidate in candidates:
            candidate = self._resolve(candidate)
            if 'content' in candidate:
                content = candidate['content']
                media = content_type.split(';', 1)[0].strip() if content_type else None
                if media is not None and 'json' not in media:
                    raise ContractError('Unsupported response content type')
                if media is None or media not in content:
                    # The wire media is a JSON type the pinned contract does
                    # not name. Amazon's Ads API answers some
                    # vendor-versioned operations with plain
                    # application/json even when the vendor media was
                    # requested; the sibling advertising_data path already
                    # accepts that body. The body is still validated in
                    # full against the pinned schema below; allow this
                    # only when every pinned JSON media type carries the
                    # same schema, so an ambiguous contract still fails
                    # closed instead of guessing which schema applies.
                    json_choices = [key for key in content if 'json' in key]
                    if not json_choices or any(
                            content[key].get('schema', {}) != content[json_choices[0]].get('schema', {})
                            for key in json_choices):
                        raise ContractError('Response content type required')
                    media = json_choices[0]
                schema = content[media].get('schema', {})
            else:
                schema = candidate.get('schema')
            if schema not in schemas:
                schemas.append(schema)
        if len(schemas) != 1:
            raise ContractError('Response status required for ambiguous contract')
        if schemas[0] is None:
            # The transport decodes a bodyless HTTP response as an empty object.
            if value is not None and value != {}:
                raise ContractError('Unexpected response body')
        else:
            self._validate(schemas[0], value)
        return deepcopy(value)

    def describe(self):
        """Return a self-contained request contract with reachable local refs only.

        Reference targets retain their original JSON Pointer locations, allowing
        clients to resolve definitions without fetching or exposing source files.
        Descriptions/examples are omitted to keep large contracts bounded.
        """
        def compact(node):
            if isinstance(node, list):
                return [compact(item) for item in node]
            if isinstance(node, dict):
                return {key: compact(value) for key, value in node.items()
                        if key not in {'description', 'example', 'examples',
                                       'externalDocs', 'x-amzn-api-sandbox'}}
            return node

        result = {'method': self.method, 'path': self.path,
                  'operation': self.operation.get('operationId'),
                  'summary': self.operation.get('summary', ''),
                  'parameters': [compact(spec) for spec in self.parameters.values()]}
        request = self.operation.get('requestBody')
        if request is not None:
            result['requestBody'] = compact(request)
        else:
            bodies = [spec for (location, _), spec in self.parameters.items()
                      if location == 'body']
            if bodies:
                result['body_schema'] = compact(bodies[0]['schema'])
                result['body_required'] = bodies[0].get('required', False)
                result['content_types'] = self.operation.get(
                    'consumes', self.document.get('consumes', ['application/json']))
        pending = [result]
        visited = set()
        while pending:
            node = pending.pop()
            if isinstance(node, list):
                pending.extend(node)
            elif isinstance(node, dict):
                ref = node.get('$ref')
                if isinstance(ref, str) and ref not in visited:
                    visited.add(ref)
                    parts = [part.replace('~1', '/').replace('~0', '~')
                             for part in ref[2:].split('/')]
                    target = self.document
                    try:
                        for part in parts:
                            target = target[part]
                    except (KeyError, TypeError):
                        raise ContractError('Unresolved local contract reference') from None
                    target = compact(target)
                    destination = result
                    for part in parts[:-1]:
                        destination = destination.setdefault(part, {})
                        if not isinstance(destination, dict):
                            raise ContractError('Unsupported reference location in description')
                    destination[parts[-1]] = target
                    pending.append(target)
                pending.extend(value for key, value in node.items()
                               if key not in {'enum', 'default', 'example', 'examples'})
            if len(json.dumps(result, separators=(',', ':')).encode('utf-8')) > 80_000:
                raise ContractError('Request contract exceeds 80KB description limit; use the pinned provider model for this operation')
        return deepcopy(result)
