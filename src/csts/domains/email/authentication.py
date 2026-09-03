from __future__ import annotations
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from csts.core.observability import Observability
from csts.core.observations import Observation

class AuthenticationType(StrEnum): SPF_RESULT="SPF_RESULT"; DKIM_RESULT="DKIM_RESULT"; DMARC_RESULT="DMARC_RESULT"; ARC_RESULT="ARC_RESULT"
class AuthenticationResult(StrEnum): PASS="pass"; FAIL="fail"; NEUTRAL="neutral"; SOFTFAIL="softfail"; NONE="none"; TEMPERROR="temperror"; PERMERROR="permerror"; UNKNOWN="unknown"

@dataclass(frozen=True)
class AuthenticationObservation:
    observation_id: str; mechanism: AuthenticationType; message_id: str
    result: AuthenticationResult | None = None; event_time: str | None = None; ingestion_time: str | None = None
    valid_from: str | None = None; valid_to: str | None = None; evaluated_domain: str | None = None
    source_ip_id: str | None = None; receiver: str | None = None; selector_id: str | None = None
    alignment_state: str | None = None; raw_evidence: str | None = None; source_dataset: str | None = None
    confidence: float | None = None; provenance_id: str | None = None; observability: Observability = Observability.OBSERVED
    def to_observation(self) -> Observation:
        if self.observability != Observability.OBSERVED and self.result is not None:
            raise ValueError("an unobserved authentication result cannot carry a result")
        details: dict[str, Any] = {"mechanism": self.mechanism.value, "result": self.result.value if self.result else None, "evaluated_domain": self.evaluated_domain, "source_ip_id": self.source_ip_id, "receiver": self.receiver, "selector_id": self.selector_id, "alignment_state": self.alignment_state, "source_dataset": self.source_dataset}
        obs=Observation(self.observation_id, self.mechanism.value, self.message_id, self.event_time, self.ingestion_time, self.valid_from, self.valid_to, details, self.raw_evidence, self.provenance_id, self.observability, self.confidence)
        obs.validate(); return obs
