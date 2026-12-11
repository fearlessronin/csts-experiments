"""Reversible JSON representation for nested summary values."""

_TAG = "$csts"


def encode(value):
    if isinstance(value, tuple):
        return {_TAG: "tuple", "items": [encode(item) for item in value]}
    if isinstance(value, list):
        return [encode(item) for item in value]
    if isinstance(value, dict):
        if _TAG in value or any(not isinstance(key, str) for key in value):
            import json
            pairs = [[encode(key), encode(item)] for key, item in value.items()]
            return {_TAG: "mapping", "items": sorted(pairs, key=lambda pair: json.dumps(pair[0], sort_keys=True))}
        return {key: encode(item) for key, item in value.items()}
    return value


def decode(value):
    if isinstance(value, list):
        return [decode(item) for item in value]
    if isinstance(value, dict):
        if value.get(_TAG) == "tuple":
            return tuple(decode(item) for item in value["items"])
        if value.get(_TAG) == "mapping":
            return {decode(key): decode(item) for key, item in value["items"]}
        return {key: decode(item) for key, item in value.items()}
    return value
