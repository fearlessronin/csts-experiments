"""Descriptive email motifs over scoped canonical evidence."""
from collections import Counter, defaultdict
from bisect import bisect_left
from statistics import mean

from csts.ids import domain_id
from csts.learning.objects import MotifState
from csts.temporal.policy import assess_record, bounds
from .auth_states import _evidence, _result
from .authentication import AuthenticationType
from .behavior import _state, _window, _counts, _ratio, _novelty


EMAIL_MOTIFS = {
    "sender_fan_out", "repeated_sender_recipient", "domain_many_mailboxes",
    "repeated_url_domain", "authentication_instability", "repeated_message_domain",
    "reply_chain_continuity", "new_sender_recipient", "repeated_conversation_participants",
    "sender_infrastructure_change", "authentication_identity_change",
}


def _messages(window):
    return (set(window.entities) | set(window.observations)
            | {source for source in window.outgoing
               if window.targets(source, "SENT_BY") or window.targets(source, "SENT_TO")
               or window.targets(source, "CONTAINS_URL")})


def _stamp(window, message):
    evidence = list(window.entities.get(message, ()))
    if not evidence:
        evidence = [row for kind in ("SENT_BY", "SENT_TO", "CONTAINS_URL", "REPLY_TO")
                    for row in window.edges(message, kind)]
    if not evidence:
        evidence = window.authentication(message)
    stamps = {assess_record(row, policy=window.policy).timestamp for row in evidence}
    return next(iter(stamps)) if len(stamps) == 1 else None


def _recurrence(window, messages, covered_windows):
    intervals = sorted(bounds(start, end) for start, end in covered_windows)
    if (any(start < window.start or end > window.end for start, end in intervals)
            or any(a[1] > b[0] for a, b in zip(intervals, intervals[1:]))):
        raise ValueError("covered windows must be disjoint and contained in the observation interval")
    times = sorted(stamp for message in messages if (stamp := _stamp(window, message)) is not None)
    occupied = sum(bisect_left(times, start) < bisect_left(times, end) for start, end in intervals)
    gaps = [(right - left).total_seconds() for left, right in zip(times, times[1:])]
    return {
        "eligible_windows": len(intervals), "occupied_windows": occupied,
        "covered_windows": [[start.isoformat(), end.isoformat()] for start, end in intervals],
        "recurrence_proportion": _ratio(occupied, len(intervals)),
        "timed_message_count": len(times), "mean_interarrival_seconds": mean(gaps) if gaps else None,
        "min_interarrival_seconds": min(gaps) if gaps else None,
        "max_interarrival_seconds": max(gaps) if gaps else None,
    }


def _domain_roles(window, focal, messages, other_domain_relations):
    by_role = defaultdict(set)
    for message in messages:
        for role in ("sender", "recipient"):
            if focal in window.domains(message, role=role):
                by_role[role].add(message)
        if any(focal in window.targets(url, "USES_DOMAIN") for url in window.urls(message)):
            by_role["url"].add(message)
        for _, row, data in _evidence(window, message):
            evaluated = data.get("evaluated_domain")
            if evaluated and _result(row, data) is not None:
                try:
                    matched = evaluated == focal or domain_id(evaluated) == focal
                except (ValueError, UnicodeError):
                    matched = False
                if matched:
                    by_role["evaluated_authentication"].add(message)
        for kind in other_domain_relations:
            if focal in window.targets(message, kind):
                by_role[f"relation:{kind}"].add(message)
    return by_role


def _concentration(counts):
    total = sum(counts.values())
    return sum((count / total) ** 2 for count in counts.values()) if total else None


def _mailbox_messages(window, mailboxes):
    return set().union(*(window.sent(mailbox) | window.received(mailbox) for mailbox in mailboxes))


def _authentication_changes(window, messages, mechanism, fields):
    by_time = defaultdict(list)
    for message in sorted(messages):
        stamp = _stamp(window, message)
        if stamp is not None:
            by_time[stamp].append(message)
    transitions = Counter()
    pairs = []
    prior = None
    compared = Counter()
    changes = Counter()
    categories = Counter()
    for stamp, group in sorted(by_time.items()):
        evidence = [(row, data) for message in group for kind, row, data in _evidence(window, message)
                    if kind == mechanism and _result(row, data) is not None]
        if len(group) != 1:
            status = "ambiguous"
        elif not evidence:
            status = "missing"
        elif len(evidence) != 1 or not evidence[0][1].get("receiver"):
            status = "ambiguous"
        else:
            status = "observed"
        categories[status] += len(group)
        if prior is not None:
            prior_status, prior_evidence, prior_group = prior
            if "missing" in (prior_status, status) and prior_status != status:
                transitions[f"{prior_status}_to_{status}"] += 1
            if status == prior_status == "observed":
                left, right = prior_evidence[0][1], evidence[0][1]
                compatible = all(left.get(field) == right.get(field) for field in
                                 ("receiver", "verification_basis", "evaluated_identity_type"))
                compatible &= str(left.get("authentication_context") or "").partition(":")[0] == (
                    str(right.get("authentication_context") or "").partition(":")[0]
                )
                if compatible:
                    pairs.append({"messages": [prior_group[0], group[0]],
                                  "observations": [prior_evidence[0][0].get("observation_id"),
                                                   evidence[0][0].get("observation_id")]})
                    for field in fields:
                        if left.get(field) is not None and right.get(field) is not None:
                            compared[field] += 1
                            changes[field] += left[field] != right[field]
        prior = status, evidence, group
    return {"mechanism": mechanism, "compatible_pairs": pairs, "compatible_pair_count": len(pairs),
            "comparison_denominators": dict(compared),
            "change_counts": {field: changes[field] if compared[field] else None for field in fields},
            "coverage_counts": dict(categories), "untimed_messages": len(messages) - sum(categories.values()),
            "missing_evidence_transitions": dict(transitions)}


def build_email_motif_state(motif_type, focal_id, start, end, relations, observations=(), *,
                            recipient_id=None, covered_windows=(), prior_start=None,
                            prior_relations=(), prior_observations=(), prior_entities=(),
                            mechanism="SPF_RESULT", other_domain_relations=(), **scope):
    if motif_type not in EMAIL_MOTIFS:
        raise ValueError(f"unsupported email motif template: {motif_type}")
    other_domain_relations = tuple(sorted(set(other_domain_relations)))
    window = _window(start, end, relations, observations, scope)
    history = (_window(prior_start, window.start, prior_relations, prior_observations,
                       dict(scope, entities=prior_entities)) if prior_start is not None else None)
    historical = set()
    extra_rows = []
    summaries = {}
    messages = window.sent(focal_id)
    if motif_type == "sender_fan_out":
        recipients = _counts(window, messages, "SENT_TO")
        per_message = Counter(len(window.targets(message, "SENT_TO")) for message in messages
                              if window.targets(message, "SENT_TO"))
        domains = {domain for message in messages for domain in window.domains(message, role="recipient")}
        summaries = {"unique_recipient_count": len(recipients) or None,
                     "recipient_domain_count": len(domains) or None,
                     "recipients_per_message_distribution": dict(sorted(per_message.items())),
                     "recipient_concentration": _concentration(recipients),
                     "messages_without_recipient_evidence": len(messages) - sum(per_message.values())}
    elif motif_type in {"repeated_sender_recipient", "new_sender_recipient"}:
        if recipient_id is None:
            raise ValueError("sender-recipient motifs require recipient_id")
        messages &= window.received(recipient_id)
        if history:
            historical = history.sent(focal_id) & history.received(recipient_id)
        summaries = _recurrence(window, messages, covered_windows)
        summaries.update(relationship_persistence=bool(historical and messages) if history else None,
                         previously_unseen_in_history=bool(messages and not historical) if history else None)
        if motif_type == "new_sender_recipient":
            summaries["new_association_count"] = (int(bool(messages and not historical))
                                                  if history else None)
    elif motif_type == "domain_many_mailboxes":
        mailboxes = window.sources(focal_id, "USES_DOMAIN")
        mailboxes &= {mailbox for mailbox in mailboxes if window.sent(mailbox) or window.received(mailbox)}
        messages = _mailbox_messages(window, mailboxes)
        counts = {mailbox: len(window.sent(mailbox) | window.received(mailbox)) for mailbox in mailboxes}
        previous = None
        if history:
            previous = {mailbox for mailbox in history.sources(focal_id, "USES_DOMAIN")
                        if history.sent(mailbox) or history.received(mailbox)}
            historical = _mailbox_messages(history, previous)
        relation_ids = {(row.get("relation_id") or mailbox, row.get("provenance_id"))
                        for mailbox in mailboxes for row in window.edges(mailbox, "USES_DOMAIN")
                        if row["dst_id"] == focal_id}
        summaries = {"mailbox_ids": sorted(mailboxes), "unique_mailbox_count": len(mailboxes),
                     "domain_mailbox_relation_count": len(relation_ids),
                     "mailbox_concentration": _concentration(counts), **_novelty(mailboxes, previous)}
    elif motif_type in {"repeated_url_domain", "repeated_message_domain"}:
        roles = _domain_roles(window, focal_id, _messages(window), other_domain_relations)
        prior_roles = _domain_roles(history, focal_id, _messages(history), other_domain_relations) if history else {}
        if motif_type == "repeated_url_domain":
            messages = roles["url"]
            historical = prior_roles.get("url", set())
            summaries = _recurrence(window, messages, covered_windows)
            summaries.update(
                distinct_senders=len(_counts(window, messages, "SENT_BY")) or None,
                distinct_recipients=len(_counts(window, messages, "SENT_TO")) or None,
                previously_unseen_in_history=bool(messages and not historical) if history else None)
        else:
            messages = set().union(*roles.values())
            historical = set().union(*prior_roles.values())
            summaries = {"domain_roles": {role: {"message_ids": sorted(selected),
                                                 "occurrence_count": len(selected)}
                                          for role, selected in sorted(roles.items())}}
            if history:
                summaries["historical_domain_role_counts"] = {
                    role: len(selected) for role, selected in sorted(prior_roles.items())
                }
            extra_rows = [row for message in sorted(messages) for kind in other_domain_relations
                          for row in window.edges(message, kind) if row["dst_id"] == focal_id]
            if history:
                extra_rows += [row for message in sorted(historical) for kind in other_domain_relations
                               for row in history.edges(message, kind) if row["dst_id"] == focal_id]
    elif motif_type in {"authentication_instability", "authentication_identity_change"}:
        mechanism = AuthenticationType(mechanism).value
        fields = (("evaluated_domain", "evaluated_identity", "selector_id")
                  if motif_type == "authentication_identity_change"
                  else ("result", "evaluated_domain", "alignment_state", "selector_id"))
        summaries = _authentication_changes(window, messages, mechanism, fields)
        if history:
            historical = history.sent(focal_id)
            summaries["historical_authentication"] = _authentication_changes(
                history, historical, mechanism, fields)
    elif motif_type == "reply_chain_continuity":
        in_window = _messages(window)
        messages |= ({message for message in in_window if focal_id in window.targets(message, "REPLY_TO")}
                     | ({focal_id} if focal_id in in_window else set()))
        messages = {message for message in messages if window.targets(message, "REPLY_TO")}
        summaries = {"reply_edges": sorted({(message, target) for message in messages
                                            for target in window.targets(message, "REPLY_TO")}),
                     "in_window_reply_targets": sorted({target for message in messages
                                                         for target in window.targets(message, "REPLY_TO")
                                                         if target in in_window})}
    elif motif_type == "repeated_conversation_participants":
        counts = _counts(window, messages, "SENT_TO")
        summaries = {"recurring_participants": {key: count for key, count in sorted(counts.items()) if count > 1}}
    elif motif_type == "sender_infrastructure_change":
        current = {row["dst_id"] for message in messages for row in window.infrastructure(message)}
        historical = history.sent(focal_id) if history else set()
        previous = {row["dst_id"] for message in historical for row in history.infrastructure(message)} if history else set()
        summaries = {"infrastructure_ids": sorted(current),
                     "newly_observed_ids": sorted(current - previous) if current and previous else None,
                     "no_longer_observed_ids": sorted(previous - current) if current and previous else None}

    summaries.update(recipient_id=recipient_id, other_domain_relations=other_domain_relations,
                     occurrence_count=len(messages), supporting_message_count=len(messages),
                     historical_message_count=len(historical) if history else None,
                     historical_observation_coverage=("eligible_evidence" if historical else
                                                     "no_eligible_evidence" if history else "unavailable"))
    state = _state(window, focal_id, f"motif_{motif_type}", messages, summaries,
                   history=history, historical_messages=historical, extra_rows=extra_rows,
                   identity_context={"recipient": recipient_id, "mechanism": mechanism,
                                     "coverage": summaries.get("covered_windows"),
                                     "other_domain_relations": other_domain_relations})
    return MotifState(**{**vars(state), "motif_type": motif_type})
