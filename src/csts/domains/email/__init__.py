"""Email domain vocabulary and authentication observations."""
from .authentication import AuthenticationObservation, AuthenticationResult, AuthenticationType, VerificationBasis
from .schema import EmailEntityType, EmailRelationshipType, RELATION_SIGNATURES
from .queries import EmailWindow
from .behavior import build_recipient_state, build_sender_recipient_state
from .states import build_authentication_state, build_domain_state, build_email_interaction_state, build_email_motif_state, build_email_subgraph_state, build_mailbox_state, build_message_state, build_sender_state
__all__ = ["AuthenticationObservation", "AuthenticationResult", "AuthenticationType", "EmailEntityType", "EmailRelationshipType", "RELATION_SIGNATURES", "build_authentication_state", "build_domain_state", "build_email_interaction_state", "build_email_motif_state", "build_email_subgraph_state", "build_mailbox_state", "build_message_state", "build_sender_state"]
__all__ += ["EmailWindow", "VerificationBasis", "build_recipient_state", "build_sender_recipient_state"]
