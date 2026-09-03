"""Email domain vocabulary and authentication observations."""
from .authentication import AuthenticationObservation, AuthenticationResult, AuthenticationType
from .schema import EmailEntityType, EmailRelationshipType, RELATION_SIGNATURES
__all__ = ["AuthenticationObservation", "AuthenticationResult", "AuthenticationType", "EmailEntityType", "EmailRelationshipType", "RELATION_SIGNATURES"]
