from __future__ import annotations

from enum import StrEnum


class EntityType(StrEnum):
    USER = "User"
    HOST = "Host"
    EXTERNAL_ENTITY = "ExternalEntity"
    PROCESS = "Process"
    FILE = "File"


class RelationshipType(StrEnum):
    AUTHENTICATES_TO = "AUTHENTICATES_TO"
    CONNECTS_TO = "CONNECTS_TO"
    EXECUTES = "EXECUTES"
    WRITES = "WRITES"
    MODIFIES = "MODIFIES"
