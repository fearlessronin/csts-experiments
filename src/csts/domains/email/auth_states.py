"""Windowed summaries of canonical authentication evidence."""
from collections import Counter, defaultdict
import json

from .authentication import AuthenticationResult, AuthenticationType
from .behavior import _state, _window

MECHANISMS = tuple(AuthenticationType)
JOINTS = {
    "spf_dkim": MECHANISMS[:2],
    "spf_dkim_dmarc": MECHANISMS[:3],
    "dkim_alignment": (MECHANISMS[1], "alignment"),
    "spf_alignment": (MECHANISMS[0], "alignment"),
}


def _evidence(window, message):
    seen = set()
    for row in window.authentication(message):
        data = json.loads(row.get("value_json") or "{}")
        kind = AuthenticationType(row["observation_type"])
        key = (kind, row.get("provenance_id"), row.get("evidence"),
               json.dumps(data, sort_keys=True))
        if key not in seen:
            seen.add(key)
            yield kind, row, data


def _result(row, data):
    if row.get("observability") == "OBSERVED" and data.get("result") in set(AuthenticationResult):
        return data["result"]


def _joint(by_message, fields):
    counts = Counter()
    complete_messages = 0
    ambiguous_messages = 0
    for evidence in by_message.values():
        contexts = defaultdict(list)
        conflict = False
        for number, (kind, row, data) in enumerate(evidence):
            result = _result(row, data)
            if result is None:
                continue
            token = data.get("authentication_context")
            # A receiver name alone does not prove observations came from one evaluation.
            context = (row.get("provenance_id"), token, data.get("receiver")) if token else (number,)
            contexts[context].append((kind, result, data.get("alignment_state")))
        candidates = set()
        for entries in contexts.values():
            if fields[-1] == "alignment":
                candidates.update((result, alignment) for kind, result, alignment in entries if kind == fields[0])
            else:
                choices = [{result for kind, result, _ in entries if kind == field} for field in fields]
                conflict |= any(len(values) > 1 for values in choices)
                candidates.add(tuple(next(iter(values)) if len(values) == 1 else None for values in choices))
        candidates.discard((None,) * len(fields))
        candidates = candidates or {(None,) * len(fields)}
        complete = {item for item in candidates if all(value is not None for value in item)}
        complete_messages += bool(complete)
        ambiguous_messages += conflict or len(candidates) > 1
        counts.update(candidates)
    return {
        "eligible_messages": len(by_message),
        "messages_with_complete_tuple": complete_messages,
        "messages_without_complete_tuple": len(by_message) - complete_messages,
        "complete_tuple_count": sum(count for values, count in counts.items() if all(v is not None for v in values)),
        "incomplete_tuple_count": sum(count for values, count in counts.items() if any(v is None for v in values)),
        "ambiguous_messages": ambiguous_messages,
        "tuples": [{"values": values, "observed_mask": tuple(value is not None for value in values), "count": count}
                   for values, count in sorted(counts.items(), key=lambda item: str(item[0]))],
    }


def _messages(window, scope_kind, subject_id, organization_mailboxes):
    cohort = set(window.entities) | {key for key in window.outgoing
                                    if window.targets(key, "SENT_BY") or window.targets(key, "SENT_TO")}
    cohort.update(message for message in window.observations if window.authentication(message))
    if scope_kind == "message":
        return cohort & {subject_id}
    if scope_kind == "sender":
        return window.sent(subject_id)
    if scope_kind == "recipient":
        return window.received(subject_id)
    if scope_kind == "sender_domain":
        return {message for message in cohort if subject_id in window.domains(message, role="sender")}
    if scope_kind == "cohort":
        return cohort
    if scope_kind == "organization" and organization_mailboxes is not None:
        return set().union(*(window.sent(mailbox) | window.received(mailbox)
                             for mailbox in organization_mailboxes))
    raise ValueError("organization scope requires explicit canonical membership; unsupported scope otherwise")


def _infrastructure(by_message):
    fields = ("evaluated_domain", "source_ip_id", "selector_id", "receiver")
    identities = {field: set() for field in fields}
    alignments = Counter()
    for evidence in by_message.values():
        for kind, row, data in evidence:
            if row.get("observability") != "OBSERVED":
                continue
            for field in fields:
                if data.get(field):
                    identities[field].add(data[field])
            if data.get("alignment_state"):
                alignments[f"{kind}:{data['alignment_state']}"] += 1
    return identities, alignments


def build_authentication_state(subject_id, start, end, relations, observations, *,
                               scope_kind="message", organization_mailboxes=None,
                               trust_policy=None, trust_policy_id=None, prior_start=None,
                               prior_relations=(), prior_observations=(), prior_entities=(), **scope):
    """Trust callback must validate context and provenance and return a boolean."""
    if (trust_policy is None) != (trust_policy_id is None):
        raise ValueError("trust policy and named policy identifier must be supplied together")
    organization_mailboxes = tuple(organization_mailboxes) if organization_mailboxes is not None else None
    window = _window(start, end, relations, observations, scope)
    messages = _messages(window, scope_kind, subject_id, organization_mailboxes)
    by_message = {message: list(_evidence(window, message)) for message in sorted(messages)}
    distributions = {}
    for mechanism in MECHANISMS:
        counts, observability, evidence_classes, alignments = Counter(), Counter(), Counter(), Counter()
        reported_messages = trusted_results = conflicts = 0
        for evidence in by_message.values():
            reported = []
            for kind, row, data in evidence:
                if kind != mechanism:
                    continue
                observability[row.get("observability") or "MISSING"] += 1
                origin = window.provenance.get(row.get("provenance_id"), {})
                evidence_classes[data.get("evidence_class") or origin.get("evidence_class") or "UNSPECIFIED"] += 1
                if data.get("alignment_state") and row.get("observability") == "OBSERVED":
                    alignments[data["alignment_state"]] += 1
                result = _result(row, data)
                if result is not None and data.get("verification_basis", "reported") == "reported":
                    reported.append(result)
                    if trust_policy and trust_policy(row, data, origin):
                        trusted_results += 1
            counts.update(reported)
            reported_messages += bool(reported)
            conflicts += len(set(reported)) > 1
        denominator = sum(counts.values())
        distributions[mechanism] = {
            "eligible_messages": len(messages), "messages_with_reported_results": reported_messages,
            "messages_without_reported_results": len(messages) - reported_messages,
            "messages_with_unavailable_results": len(messages) - reported_messages,
            "trusted_results": trusted_results if trust_policy else None,
            "reported_result_count": denominator,
            "result_counts": {result: counts[result] for result in AuthenticationResult},
            "result_proportions": {result: counts[result] / denominator if denominator else None
                                   for result in AuthenticationResult},
            "observability_counts": dict(observability), "evidence_class_counts": dict(evidence_classes),
            "alignment_counts": dict(alignments), "conflicting_or_ambiguous_messages": conflicts,
        }
    infrastructure, alignment = _infrastructure(by_message)
    history = None
    historical_messages = set()
    previous = prior_alignment = None
    if prior_start is not None:
        history = _window(prior_start, window.start, prior_relations, prior_observations,
                          dict(scope, entities=prior_entities))
        historical_messages = _messages(history, scope_kind, subject_id, organization_mailboxes)
        previous, prior_alignment = _infrastructure({
            message: list(_evidence(history, message)) for message in sorted(historical_messages)
        })
    summaries = {
        "authentication_scope": scope_kind, "trust_policy_id": trust_policy_id,
        "organization_mailboxes": sorted(set(organization_mailboxes or ())),
        "eligible_message_count": len(messages), "mechanisms": distributions,
        "mechanism_counts": dict(Counter(kind for rows in by_message.values() for kind, _, _ in rows)),
        "authentication_observability": dict(Counter(
            row.get("observability") or "MISSING" for rows in by_message.values() for _, row, _ in rows)),
        "joint": {name: _joint(by_message, fields) for name, fields in JOINTS.items()},
        "infrastructure": {field: {
            "observed_count": len(values) if values else None,
            "previously_observed_count": len(values & previous[field]) if previous and previous[field] else None,
            "newly_observed_count": len(values - previous[field]) if previous and previous[field] else None,
            "no_longer_observed_count": len(previous[field] - values) if previous and values and previous[field] else None,
        } for field, values in infrastructure.items()},
        "alignment_outcomes": dict(alignment),
        "prior_alignment_outcomes": dict(prior_alignment) if prior_alignment is not None else None,
    }
    role = f"authentication_{scope_kind}"
    return _state(window, subject_id, role, messages, summaries, history=history,
                  historical_messages=historical_messages,
                  identity_context={"trust_policy": trust_policy_id,
                                    "organization_mailboxes": sorted(set(organization_mailboxes or ()))})
