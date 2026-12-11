"""Message-centered behavioral projections with explicitly bounded history."""
from collections import Counter
from datetime import timedelta
import json
from math import log
from statistics import mean

from csts.ids import canonical_id
from csts.learning.objects import EntityState, InteractionState, TemporalSupport
from csts.temporal.policy import assess_record
from .queries import EmailWindow


def _window(start, end, relations, observations, scope):
    if "provenance" in scope:
        scope["provenance"] = tuple(scope["provenance"])
    return EmailWindow(start, end, relations, observations, **scope)


def _history(window, prior_relations, prior_start, scope):
    if prior_start is None:
        return None
    historical_scope = {key: value for key, value in scope.items() if key != "entities"}
    return _window(prior_start, window.start, prior_relations, (), historical_scope)


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _novelty(current, previous):
    if previous is None:
        return {"new_counterpart_count": None, "previously_observed_count": None,
                "novelty_ratio": None, "relationship_persistence": None}
    overlap = len(current & previous)
    return {"new_counterpart_count": len(current - previous), "previously_observed_count": overlap,
            "novelty_ratio": _ratio(len(current - previous), len(current)),
            "relationship_persistence": _ratio(overlap, len(previous))}


def _state(window, focal, role, messages, summaries, *, history=None, historical_messages=(), pair=None,
           identity_context=None, extra_rows=()):
    rows = window.evidence(messages) + list(extra_rows)
    if history is not None:
        rows.extend(history.evidence(historical_messages))
    evidence = {}
    for row in rows:
        identifier = (row.get("relation_id") or row.get("observation_id") or row.get("entity_id")
                      or json.dumps(row, sort_keys=True, default=str))
        evidence.setdefault((identifier, row.get("provenance_id")), row)
    rows = list(evidence.values())
    entity_ids = set(messages) | set(historical_messages)
    entity_ids.update(pair or (focal,))
    entity_ids.update(row[key] for row in rows for key in ("src_id", "dst_id") if row.get(key))
    support = TemporalSupport(window.start.isoformat(), window.end.isoformat())
    policy = f"email_{role}"
    history_support = [history.start.isoformat(), history.end.isoformat()] if history else None
    identifiers = tuple(sorted({row["relation_id"] for row in rows if row.get("relation_id")}))
    object_id = canonical_id(
        policy, focal=focal, dataset=window.dataset, snapshot=window.snapshot,
        start=support.start_time, end=support.end_time, history=history_support,
        quality_policy=window.policy.identifier, quality_version=window.policy.version,
        allowed_qualities=sorted(window.policy.allowed), version="2", **(identity_context or {})
    )
    summaries.update(
        dataset=window.dataset, snapshot=window.snapshot, message_ids=sorted(messages),
        temporal_policy={"identifier": window.policy.identifier, "version": window.policy.version,
                         "allowed": sorted(window.policy.allowed)},
        historical_message_ids=sorted(historical_messages), historical_support=history_support,
        historical_coverage=("eligible_evidence" if historical_messages else
                             "no_eligible_evidence" if history else "unavailable"),
        timestamp_quality=dict(Counter(assess_record(row, policy=window.policy).quality for row in rows)),
        observation_coverage="eligible_evidence" if messages else "unavailable",
    )
    fields = dict(object_id=object_id, focal_id=focal, entity_ids=tuple(sorted(entity_ids)),
                  relation_ids=identifiers, temporal_support=support, summaries=summaries,
                  provenance_references=tuple(sorted({r["provenance_id"] for r in rows if r.get("provenance_id")})),
                  observability_summary=dict(Counter(r.get("observability") or "MISSING" for r in rows)),
                  construction_policy=policy, construction_version="2")
    if pair:
        return InteractionState(**fields, src_id=pair[0], dst_id=pair[1], relation_type="COMMUNICATES_WITH")
    return EntityState(**fields)


def _counterparts(window, messages, kind):
    return {target for message in messages for target in window.targets(message, kind)}


def _diversity(counts):
    if not counts:
        return None
    total = sum(counts.values())
    return -sum((count / total) * log(count / total) for count in counts.values())


def _counts(window, messages, kind):
    return Counter(target for message in messages for target in window.targets(message, kind))


def _message_features(window, messages):
    sizes = []
    for message in sorted(messages):
        for row in window.entities.get(message, ()):
            attrs = json.loads(row.get("attrs_json") or "{}")
            size = attrs.get("size_bytes")
            if isinstance(size, (int, float)) and size >= 0:
                sizes.append(size)
                break
    urls = _counterparts(window, messages, "CONTAINS_URL")
    attachments = _counterparts(window, messages, "HAS_ATTACHMENT")
    infrastructure = {edge["dst_id"] for message in messages for edge in window.infrastructure(message)}
    return {"message_size_samples": len(sizes), "mean_message_size_bytes": mean(sizes) if sizes else None,
            "unique_url_count": len(urls) or None, "unique_attachment_count": len(attachments) or None,
            "infrastructure_ids": sorted(infrastructure) or None}


def build_sender_state(sender_id, start, end, relations, observations=(), prior_relations=(),
                       *, prior_start=None, **scope):
    window = _window(start, end, relations, observations, scope)
    history = _history(window, prior_relations, prior_start, scope)
    messages = window.sent(sender_id)
    counts = _counts(window, messages, "SENT_TO")
    historical = history.sent(sender_id) if history else set()
    previous = _counterparts(history, historical, "SENT_TO") if history else None
    domains = {domain for message in messages for domain in window.domains(message, role="recipient")}
    novelty = _novelty(set(counts), previous)
    summaries = dict(
        message_count=len(messages), send_frequency=len(messages),
        sending_frequency_per_hour=len(messages) / ((window.end-window.start) / timedelta(hours=1)),
        unique_recipient_count=len(counts) or None, recipient_fanout=len(counts) or None,
        unique_recipient_domain_count=len(domains) or None,
        recipient_concentration=sum((n/sum(counts.values()))**2 for n in counts.values()) if counts else None,
        new_recipient_count=novelty["new_counterpart_count"] if counts else None,
        previously_observed_recipient_count=novelty["previously_observed_count"],
        recipient_novelty_ratio=novelty["novelty_ratio"],
        relationship_persistence=novelty["relationship_persistence"],
        **_message_features(window, messages),
    )
    return _state(window, sender_id, "sender", messages, summaries,
                  history=history, historical_messages=historical)


def _mailbox(mailbox_id, start, end, relations, observations, prior_relations, prior_start, role, scope):
    window = _window(start, end, relations, observations, scope)
    history = _history(window, prior_relations, prior_start, scope)
    incoming, outgoing = window.received(mailbox_id), window.sent(mailbox_id)
    senders, recipients = _counts(window, incoming, "SENT_BY"), _counts(window, outgoing, "SENT_TO")
    counterparts = Counter()
    for message in incoming | outgoing:
        peers = set()
        if message in incoming:
            peers.update(window.targets(message, "SENT_BY"))
        if message in outgoing:
            peers.update(window.targets(message, "SENT_TO"))
        counterparts.update(peers)
    historical = (history.received(mailbox_id) | history.sent(mailbox_id)) if history else set()
    previous = None if history is None else (
        _counterparts(history, history.received(mailbox_id), "SENT_BY")
        | _counterparts(history, history.sent(mailbox_id), "SENT_TO")
    )
    messages = incoming | outgoing
    replies = sum(bool(window.targets(message, "REPLY_TO")) for message in messages)
    summaries = dict(
        incoming_message_count=len(incoming), outgoing_message_count=len(outgoing),
        unique_counterpart_count=len(counterparts) or None,
        sender_diversity=_diversity(senders), recipient_diversity=_diversity(recipients),
        recurring_counterpart_count=sum(count > 1 for count in counterparts.values()) if counterparts else None,
        incoming_ratio=_ratio(len(incoming), len(incoming)+len(outgoing)),
        outgoing_ratio=_ratio(len(outgoing), len(incoming)+len(outgoing)),
        reply_message_count=replies or None, internal_external=None,
        **_novelty(set(counterparts), previous if counterparts else None),
    )
    return _state(window, mailbox_id, role, messages, summaries,
                  history=history, historical_messages=historical)


def build_recipient_state(recipient_id, start, end, relations, observations=(), *,
                          prior_relations=(), prior_start=None, **scope):
    return _mailbox(recipient_id, start, end, relations, observations,
                    prior_relations, prior_start, "recipient", scope)


def build_mailbox_state(mailbox_id, start, end, relations, observations=(), *,
                        prior_relations=(), prior_start=None, **scope):
    return _mailbox(mailbox_id, start, end, relations, observations,
                    prior_relations, prior_start, "mailbox", scope)


def build_domain_state(domain_id, start, end, relations, observations=(), *,
                       prior_relations=(), prior_start=None, **scope):
    window = _window(start, end, relations, observations, scope)
    history = _history(window, prior_relations, prior_start, scope)
    messages = window.domain_messages(domain_id)
    historical = history.domain_messages(domain_id) if history else set()
    def members(index, selected, kinds=("SENT_BY", "SENT_TO")):
        return {identity for message in selected for kind in kinds
                for identity in index.targets(message, kind)
                if domain_id in index.targets(identity, "USES_DOMAIN")}

    rows = window.evidence(messages)
    sending_messages = {message for message in messages if domain_id in window.domains(message, role="sender")}
    infrastructure = {row["dst_id"] for message in sending_messages for row in window.infrastructure(message)}
    summaries = dict(
        message_count=len(messages),
        sender_ids=sorted(members(window, messages, ("SENT_BY",))),
        recipient_ids=sorted(members(window, messages, ("SENT_TO",))),
        sending_infrastructure_ids=sorted(infrastructure) or None,
        associated_url_ids=sorted({url for message in messages for url in window.urls(message)
                                   if domain_id in window.targets(url, "USES_DOMAIN")}) or None,
        relationship_type_count=len({row["rel_type"] for row in rows if row.get("rel_type")}),
        authentication_distribution=dict(Counter(
            f"{row['observation_type']}:{row.get('observability') or 'MISSING'}"
            for message in sorted(messages) for row in window.authentication(message))),
        **_novelty(members(window, messages), members(history, historical) if history else None),
    )
    return _state(window, domain_id, "domain", messages, summaries,
                  history=history, historical_messages=historical)


def build_sender_recipient_state(sender_id, recipient_id, start, end, relations, observations=(),
                                 *, prior_relations=(), prior_start=None, **scope):
    window = _window(start, end, relations, observations, scope)
    history = _history(window, prior_relations, prior_start, scope)
    messages = window.sent(sender_id) & window.received(recipient_id)
    historical = (history.sent(sender_id) & history.received(recipient_id)) if history else set()
    def instants(index, selected):
        return [min(assess_record(row, policy=index.policy).timestamp
                    for row in index.edges(message, "SENT_BY") if row["dst_id"] == sender_id)
                for message in sorted(selected)]

    times = sorted(instants(window, messages))
    past = instants(history, historical) if history else []
    gaps = [(b-a).total_seconds() for a, b in zip(times, times[1:])]
    replies = sum(bool(window.targets(message, "REPLY_TO")) for message in messages)
    summaries = dict(
        interaction_count=len(messages), historical_interaction_count=len(historical) if history else None,
        first_observed_interaction=min(times+past).isoformat() if times or past else None,
        most_recent_observed_interaction=max(times+past).isoformat() if times or past else None,
        mean_interarrival_seconds=mean(gaps) if gaps else None,
        min_interarrival_seconds=min(gaps) if gaps else None, max_interarrival_seconds=max(gaps) if gaps else None,
        relationship_persistence=bool(messages and historical) if history else None,
        directionality="sender_to_recipient", reply_message_count=replies or None,
    )
    return _state(window, f"{sender_id}->{recipient_id}", "sender_recipient", messages, summaries,
                  history=history, historical_messages=historical, pair=(sender_id, recipient_id))
