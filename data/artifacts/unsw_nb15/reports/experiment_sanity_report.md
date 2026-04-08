# UNSW Experiment Sanity Report

- Normalized rows: 2540047
- Unique src IPs: 43
- Unique dst IPs: 47
- Unique combined endpoints: 49
- Experiments can proceed: True

## Host Entity Sanity
- Reported Host entities: 49
- Unique Host canonical names: 49
- Likely mapping issue: False
- Assessment: Host count appears consistent with endpoint cardinality under the current thin mapping.

## Window Labels by Scale
- 30s: {'malicious': 76773, 'benign': 92564}
- 60s: {'malicious': 50634, 'benign': 34035}
- 300s: {'malicious': 10927, 'benign': 6007}
- 900s: {'malicious': 3646, 'benign': 1999}
