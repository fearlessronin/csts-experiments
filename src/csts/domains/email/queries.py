"""Canonical, scoped message queries over a single observation interval."""
from collections import defaultdict
from itertools import product

from csts.temporal.history import select_records
from csts.temporal.policy import STRICT, bounds
from .authentication import AuthenticationType


class EmailWindow:
    def __init__(self, start, end, relations, observations=(), *, entities=(),
                 dataset=None, snapshot=None, provenance=(), temporal_policy=STRICT):
        self.start, self.end = bounds(start, end)
        self.dataset, self.snapshot = dataset, snapshot
        self.policy = temporal_policy
        self.provenance = {row["provenance_id"]: row for row in provenance}

        def in_scope(row):
            source = self.provenance.get(row.get("provenance_id"), {})
            for key, alias, expected in (("dataset_id", "dataset", dataset),
                                         ("dataset_version", "snapshot", snapshot)):
                if expected is None:
                    continue
                values = [value for value in (source.get(key), row.get(key), row.get(alias))
                          if value is not None]
                if any(value != expected for value in values) or (self.provenance and not values):
                    return False
            return True

        def eligible(rows):
            return select_records(filter(in_scope, rows), start=self.start,
                                  end=self.end, policy=self.policy)

        self.outgoing = defaultdict(list)
        self.incoming = defaultdict(list)
        self.observations = defaultdict(list)
        self.entities = defaultdict(list)
        for row in eligible(relations):
            if row.get("src_id") and row.get("dst_id"):
                self.outgoing[row["src_id"]].append(row)
                self.incoming[row["dst_id"]].append(row)
        for row in eligible(observations):
            if row.get("observation_type") in {*AuthenticationType, "TIMESTAMP_QUALITY"}:
                self.observations[row.get("subject_id")].append(row)
        for row in eligible(entities):
            if row.get("entity_type") == "EmailMessage":
                self.entities[row["entity_id"]].append(row)

    def edges(self, source, kind):
        return [row for row in self.outgoing.get(source, ()) if row["rel_type"] == kind]

    def targets(self, source, kind):
        return {row["dst_id"] for row in self.edges(source, kind)}

    def sources(self, target, kind):
        return {row["src_id"] for row in self.incoming.get(target, ()) if row["rel_type"] == kind}

    def sent(self, sender):
        return self.sources(sender, "SENT_BY")

    def received(self, recipient):
        return self.sources(recipient, "SENT_TO")

    def pairs(self, message):
        return set(product(self.targets(message, "SENT_BY"), self.targets(message, "SENT_TO")))

    def domains(self, message, *, role):
        if role not in {"sender", "recipient"}:
            raise ValueError("role must be sender or recipient")
        kind = "SENT_BY" if role == "sender" else "SENT_TO"
        return {domain for mailbox in self.targets(message, kind)
                for domain in self.targets(mailbox, "USES_DOMAIN")}

    def domain_messages(self, domain):
        return (set().union(*(self.sent(m) | self.received(m)
                              for m in self.sources(domain, "USES_DOMAIN")))
                | set().union(*(self.sources(url, "CONTAINS_URL")
                                for url in self.sources(domain, "USES_DOMAIN"))))

    def urls(self, message):
        return self.targets(message, "CONTAINS_URL")

    def infrastructure(self, message):
        """Return canonical path edges through selectors, IPs and ASNs."""
        roots = {message} | self.targets(message, "SENT_BY") | self.domains(message, role="sender")
        roots |= self.urls(message)
        edges = [r for node in sorted(roots) for kind in ("SIGNED_BY", "USES_IP", "RESOLVES_TO")
                 for r in self.edges(node, kind)]
        return edges + [r for node in sorted({edge["dst_id"] for edge in edges})
                        for r in self.edges(node, "ANNOUNCED_BY")]

    def authentication(self, message):
        return [row for row in self.observations.get(message, ())
                if row["observation_type"] in set(AuthenticationType)]

    def evidence(self, messages):
        """Return relevant rows behind IDs returned by the message queries."""
        rows = []
        for message in sorted(messages):
            rows.extend(self.entities.get(message, ()))
            rows.extend(self.observations.get(message, ()))
            for kind in ("SENT_BY", "SENT_TO", "CONTAINS_URL", "HAS_ATTACHMENT", "REPLY_TO"):
                rows.extend(self.edges(message, kind))
            for node in sorted(self.targets(message, "SENT_BY") | self.targets(message, "SENT_TO")
                               | self.urls(message)):
                rows.extend(self.edges(node, "USES_DOMAIN"))
            rows.extend(self.infrastructure(message))
        return rows
