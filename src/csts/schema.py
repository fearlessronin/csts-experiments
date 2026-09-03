from __future__ import annotations

from enum import StrEnum


class EntityType(StrEnum):
    USER = "User"
    HOST = "Host"
    EXTERNAL_ENTITY = "ExternalEntity"
    PROCESS = "Process"
    FILE = "File"
    NETWORK_FLOW = "NetworkFlow"
    CLOUD_RESOURCE = "CloudResource"
    CREDENTIAL = "Credential"


class RelationshipType(StrEnum):
    AUTHENTICATES_TO = "AUTHENTICATES_TO"
    CONNECTS_TO = "CONNECTS_TO"
    EXECUTES = "EXECUTES"
    WRITES = "WRITES"
    MODIFIES = "MODIFIES"
    READS = "READS"
    SPAWNS = "SPAWNS"
    OWNS = "OWNS"
    ASSOCIATED_WITH = "ASSOCIATED_WITH"
