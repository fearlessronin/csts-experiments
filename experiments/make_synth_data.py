from __future__ import annotations

import argparse
import csv
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

BASE_TIME = datetime(2025, 1, 1, 0, 0, 0, tzinfo=UTC)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic telemetry for envA/envB"
    )
    parser.add_argument("--seed", type=int, default=42, help="Deterministic seed (default: 42)")
    return parser


def ts_for(offset_seconds: int) -> str:
    return (BASE_TIME + timedelta(seconds=offset_seconds)).isoformat()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    ensure_dir(path.parent)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def maybe_blank(rng: random.Random, value: str, p: float) -> str:
    return "" if rng.random() < p else value


def gen_env_a_auth(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    users = [f"user{i:02d}" for i in range(1, 41)] + ["svc_backup", "svc_build", "admin01"]
    hosts = [f"host-a-{i:02d}" for i in range(1, 31)]
    methods = ["password", "kerberos", "ntlm", "ssh-key"]
    rows: list[dict[str, object]] = []

    # Lateral movement waves spread across time to create many positive user-window samples.
    wave_offsets = [
        3600, 7200, 10800, 14400, 18000, 21600, 25200, 28800, 32400, 36000,
        39600, 43200, 46800, 50400, 54000,
    ]
    lm_users = ["admin01", "svc_build", "user07"]
    malicious_rows: list[dict[str, object]] = []
    for w_idx, start in enumerate(wave_offsets):
        for u_idx, user in enumerate(lm_users):
            attacker_ip = f"10.10.99.{20 + u_idx}"
            for j in range(8):
                malicious_rows.append(
                    {
                        "ts": ts_for(start + u_idx * 20 + j * 7),
                        "user": user,
                        "src_ip": attacker_ip,
                        "dst_host": hosts[(w_idx * 7 + j + u_idx * 3) % len(hosts)],
                        "auth_method": "ntlm",
                        "result": "failure" if j % 5 else "success",
                        "label": 1,
                    }
                )

    benign_rows = n_total - len(malicious_rows)
    for i in range(benign_rows):
        rows.append(
            {
                "ts": ts_for(i * 11),
                "user": rng.choice(users),
                "src_ip": f"10.10.{rng.randint(1,8)}.{rng.randint(10,250)}",
                "dst_host": rng.choice(hosts),
                "auth_method": rng.choice(methods),
                "result": "success" if rng.random() < 0.92 else "failure",
                "label": 0,
            }
        )
    rows.extend(malicious_rows)
    rows.sort(key=lambda r: r["ts"])
    return rows


def gen_env_a_flow(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    internals = [f"10.20.{a}.{b}" for a in range(1, 9) for b in (10, 20, 30, 40)]
    externals = [f"198.51.100.{i}" for i in range(10, 120)]
    common_ports = [80, 443, 53, 22, 445, 3389, 8080]
    rare_ports = [4444, 5985, 5986, 8443, 9001, 1337, 7001]

    # ZDT uplift: create many window-level labels with overlap and noise.
    n_windows = 900
    positive_windows = set(rng.sample(range(n_windows), k=63))  # 7% positive windows

    row_idx = 0
    for w in range(n_windows):
        win_start = w * 1800
        is_pos_window = w in positive_windows
        # 3-6 events per window keeps many labeled windows while preserving row budget.
        n_events = 3 + (w % 4)
        for j in range(n_events):
            if row_idx >= n_total:
                break
            src_ip = rng.choice(internals)
            dst_external = rng.random() < (0.28 if is_pos_window else 0.20)
            dst_ip = rng.choice(externals if dst_external else internals)

            # Overlap: benign sometimes uses rare ports, malicious not always rare.
            if is_pos_window:
                port_pool = common_ports + rare_ports[:4]
                port_weights = [6, 6, 3, 3, 3, 2, 2, 3, 3, 2, 2]
            else:
                port_pool = common_ports + rare_ports
                port_weights = [8, 8, 4, 3, 3, 2, 2, 1, 1, 1, 1, 1, 1, 1]
            dst_port = rng.choices(port_pool, weights=port_weights, k=1)[0]

            # Bytes overlap with jitter (10-20%); malicious mean higher but not deterministic.
            if is_pos_window:
                base_out = rng.randint(1500, 120000)
                base_in = rng.randint(500, 160000)
            else:
                base_out = rng.randint(200, 85000)
                base_in = rng.randint(200, 130000)
            jitter = 1.0 + rng.uniform(-0.18, 0.18)
            bytes_out = max(50, int(base_out * jitter))
            bytes_in = max(50, int(base_in * (1.0 + rng.uniform(-0.15, 0.15))))

            rows.append(
                {
                    'ts': ts_for(win_start + rng.randint(0, 1799)),
                    'src_ip': src_ip,
                    'dst_ip': dst_ip,
                    'src_port': rng.randint(1024, 65535),
                    'dst_port': dst_port,
                    'proto': 'tcp' if rng.random() < 0.86 else 'udp',
                    'bytes_out': bytes_out,
                    'bytes_in': bytes_in,
                    'direction': 'egress' if dst_external else 'east-west',
                    'label': 1 if is_pos_window else 0,
                }
            )
            row_idx += 1
        if row_idx >= n_total:
            break

    # Fill to exact row count using additional benign windows without changing positive window count.
    while len(rows) < n_total:
        w = n_windows + (len(rows) - row_idx)
        rows.append(
            {
                'ts': ts_for(w * 1800 + rng.randint(0, 1799)),
                'src_ip': rng.choice(internals),
                'dst_ip': rng.choice(externals if rng.random() < 0.22 else internals),
                'src_port': rng.randint(1024, 65535),
                'dst_port': rng.choice(common_ports + rare_ports),
                'proto': 'tcp' if rng.random() < 0.85 else 'udp',
                'bytes_out': rng.randint(200, 90000),
                'bytes_in': rng.randint(200, 140000),
                'direction': 'egress' if rng.random() < 0.22 else 'east-west',
                'label': 0,
            }
        )
    rows.sort(key=lambda r: r['ts'])
    return rows[:n_total]


def gen_env_a_proc(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    hosts = [f"host-a-{i:02d}" for i in range(1, 21)]
    users = [f"user{i:02d}" for i in range(1, 31)] + ["svc_backup", "svc_build"]
    benign_procs = ["explorer.exe", "chrome.exe", "python.exe", "svchost.exe", "powershell.exe"]
    parents = ["explorer.exe", "services.exe", "cmd.exe"]
    dirs = [r"C:\Users\Public\Docs", r"C:\Temp", r"D:\Shares", r"C:\Projects"]
    exts = ["txt", "log", "csv", "json", "tmp", "docx"]
    rows: list[dict[str, object]] = []
    for i in range(n_total - 400):
        ext = rng.choice(exts)
        rows.append(
            {
                "ts": ts_for(90000 + i),
                "host": rng.choice(hosts),
                "user": rng.choice(users),
                "process_name": rng.choice(benign_procs),
                "parent_process": rng.choice(parents),
                "file_path": rf"{rng.choice(dirs)}\file_{i:05d}.{ext}",
                "op": "write" if rng.random() < 0.75 else "rename",
                "bytes_written": rng.randint(50, 50000),
                "entropy": round(rng.uniform(2.5, 6.5), 2),
                "ext": ext,
                "label": 0,
            }
        )
    start = 90000 + (n_total - 400)
    enc_exts = ["lock", "enc", "crypted"]
    for j in range(400):
        rows.append(
            {
                "ts": ts_for(start + j),
                "host": hosts[j % len(hosts)],
                "user": "user07",
                "process_name": "weirdsync.exe",
                "parent_process": "powershell.exe",
                "file_path": rf"D:\Shares\finance\doc_{j:05d}.{rng.choice(enc_exts)}",
                "op": "rename" if j % 3 else "write",
                "bytes_written": rng.randint(20000, 900000),
                "entropy": round(rng.uniform(7.1, 8.0), 2),
                "ext": rng.choice(enc_exts),
                "label": 1,
            }
        )
    return rows


def gen_env_b_auth(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    users = [f"emp{i:03d}" for i in range(1, 81)] + ["svc_ci", "svc_deploy", "ops_admin"]
    hosts = [f"srv-b-{i:02d}" for i in range(1, 41)]
    rows: list[dict[str, object]] = []

    # EnvB representational gap: benign roaming users regularly touch many hosts.
    roaming_users = [f"emp{i:03d}" for i in range(1, 21)] + ["svc_ci", "svc_deploy"]
    roaming_starts = [120900 + i * 1800 for i in range(20)]
    roaming_rows: list[dict[str, object]] = []
    for w_idx, start in enumerate(roaming_starts):
        for user in roaming_users:
            client_ip = f"172.16.{(w_idx % 8) + 1}.{(hash(user) % 90) + 100}"
            n_events = 5 + (w_idx % 4)  # 5-8 benign auths per 30m window
            host_stride = 3 + (w_idx % 5)
            for j in range(n_events):
                roaming_rows.append(
                    {
                        "event_time": ts_for(start + (j * 120)),
                        "acct": user,
                        "client_ip": client_ip,
                        "host": maybe_blank(rng, hosts[(j * host_stride + w_idx) % len(hosts)], 0.03),
                        "proto": rng.choice(["kerb", "password", "federated"]),
                        "outcome": "ALLOW" if rng.random() < 0.95 else "DENY",
                        "device_zone": maybe_blank(rng, rng.choice(["corp", "vpn", "edge", "dc2"]), 0.08),
                        "label": 0,
                    }
                )

    # LM waves: keep window count ~45 but reduce auth distinctiveness (few hosts, moderate counts).
    wave_offsets = [
        121000, 124600, 128200, 131800, 135400, 139000, 142600, 146200,
        149800, 153400, 157000, 160600, 164200, 167800, 171400,
    ]
    lm_users = ["ops_admin", "svc_deploy", "emp007"]
    lm_client_map = {"ops_admin": "172.16.250.14", "svc_deploy": "172.16.250.15", "emp007": "172.16.250.16"}
    lm_host_pairs = {
        "ops_admin": ["srv-b-05", "srv-b-12", "srv-b-17"],
        "svc_deploy": ["srv-b-09", "srv-b-14", "srv-b-21"],
        "emp007": ["srv-b-03", "srv-b-11", "srv-b-19"],
    }
    malicious_rows: list[dict[str, object]] = []
    for w_idx, start in enumerate(wave_offsets):
        for u_idx, user in enumerate(lm_users):
            hosts_for_user = lm_host_pairs[user]
            for j in range(6):  # lower count than envA and limited destination set
                malicious_rows.append(
                    {
                        "event_time": ts_for(start + u_idx * 19 + j * 11),
                        "acct": user,
                        "client_ip": lm_client_map[user],
                        "host": maybe_blank(rng, hosts_for_user[(w_idx + j) % len(hosts_for_user)], 0.08),
                        "proto": "password",
                        "outcome": "DENY" if j in (1, 3) else "ALLOW",
                        "device_zone": maybe_blank(rng, "vpn", 0.12),
                        "label": 1,
                    }
                )

    reserved = len(roaming_rows) + len(malicious_rows)
    benign_rows = n_total - reserved
    if benign_rows < 0:
        raise ValueError(f"envB auth overbooked rows: reserved={reserved} > n_total={n_total}")

    for i in range(benign_rows):
        rows.append(
            {
                "event_time": ts_for(120000 + i * 9),
                "acct": rng.choice(users),
                "client_ip": f"172.16.{rng.randint(1,12)}.{rng.randint(10,250)}",
                "host": maybe_blank(rng, rng.choice(hosts), 0.08),
                "proto": rng.choice(["kerb", "password", "federated"]),
                "outcome": "ALLOW" if rng.random() < 0.9 else "DENY",
                "device_zone": maybe_blank(rng, rng.choice(["corp", "vpn", "edge", "dc2"]), 0.12),
                "label": 0,
            }
        )

    rows.extend(roaming_rows)
    rows.extend(malicious_rows)
    rows.sort(key=lambda r: r["event_time"])
    return rows


def gen_env_b_flow(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    clients = [f"172.22.{a}.{b}" for a in range(1, 9) for b in (5, 15, 25, 35)]
    roaming_clients = [f"172.16.250.{i}" for i in (14, 15, 16, 44, 45, 46)]
    servers = [f"10.99.{a}.{b}" for a in range(1, 7) for b in (10, 20, 30)]
    internet = [f"203.0.113.{i}" for i in range(10, 160)]
    segs = ['prod', 'staging', 'corp', 'dmz']
    common_ports = [80, 443, 53, 22, 3306, 1433, 8080]
    admin_ports = [445, 3389, 135, 5985, 5986]
    odd_ports = [7001, 7443, 9200, 9300, 1521]

    # Representational gap + ZDT uplift: many windows, window-level labels, overlapping distributions.
    n_windows = 950
    positive_windows = set(rng.sample(range(n_windows), k=66))  # ~6.9% positives

    row_idx = 0
    for w in range(n_windows):
        win_start = 180000 + w * 1800
        is_pos_window = w in positive_windows
        n_events = 3 + ((w + 1) % 4)

        # In envB benign users often traverse more destinations; LM not solely high diversity.
        if is_pos_window:
            src_pool = roaming_clients[:3] + clients[:16]
        else:
            src_pool = clients + roaming_clients

        # Positive windows emphasize cross-subnet traversal but with overlap in bytes/ports.
        traversal_chain = [
            f"10.99.{((w + 1) % 6) + 1}.10",
            f"10.99.{((w + 3) % 6) + 1}.20",
            f"10.99.{((w + 5) % 6) + 1}.30",
            rng.choice(internet),
        ]

        for j in range(n_events):
            if row_idx >= n_total:
                break
            src_ip = rng.choice(src_pool)
            if is_pos_window and rng.random() < 0.65:
                dst_ip = traversal_chain[j % len(traversal_chain)]
            else:
                dst_ip = rng.choice(internet if rng.random() < 0.24 else servers)

            # Overlapping ports: benign sometimes uses admin/odd; malicious often but not always.
            if is_pos_window:
                port_pool = common_ports + admin_ports + odd_ports[:2]
                port_weights = [5, 7, 3, 3, 2, 2, 3, 4, 4, 2, 4, 3, 3, 1]
            else:
                port_pool = common_ports + admin_ports + odd_ports
                port_weights = [7, 9, 4, 4, 3, 3, 4, 2, 1, 1, 2, 1, 1, 1, 1, 1, 1]
            dport = rng.choices(port_pool, weights=port_weights, k=1)[0]

            # Bytes overlap + jitter.
            if is_pos_window:
                base_tx = rng.randint(1500, 90000)
                base_rx = rng.randint(300, 120000)
            else:
                base_tx = rng.randint(100, 70000)
                base_rx = rng.randint(100, 100000)
            tx = max(50, int(base_tx * (1.0 + rng.uniform(-0.2, 0.2))))
            rx = max(50, int(base_rx * (1.0 + rng.uniform(-0.18, 0.18))))

            rows.append(
                {
                    'time_seen': ts_for(win_start + rng.randint(0, 1799)),
                    'client': src_ip,
                    'server': dst_ip,
                    'dport': dport,
                    'l4': 'tcp' if rng.random() < 0.88 else 'udp',
                    'tx_bytes': tx,
                    'rx_bytes': rx,
                    'conn_state': rng.choice(['SF', 'EST', 'FIN', 'RST', 'S0']),
                    'segment': maybe_blank(rng, rng.choice(segs), 0.16),
                    'label': 1 if is_pos_window else 0,
                }
            )
            row_idx += 1
        if row_idx >= n_total:
            break

    while len(rows) < n_total:
        w = n_windows + (len(rows) - row_idx)
        rows.append(
            {
                'time_seen': ts_for(180000 + w * 1800 + rng.randint(0, 1799)),
                'client': rng.choice(clients + roaming_clients),
                'server': rng.choice(internet if rng.random() < 0.24 else servers),
                'dport': rng.choice(common_ports + admin_ports + odd_ports),
                'l4': 'tcp' if rng.random() < 0.88 else 'udp',
                'tx_bytes': rng.randint(100, 80000),
                'rx_bytes': rng.randint(100, 110000),
                'conn_state': rng.choice(['SF', 'EST', 'FIN', 'RST', 'S0']),
                'segment': maybe_blank(rng, rng.choice(segs), 0.16),
                'label': 0,
            }
        )
    rows.sort(key=lambda r: r['time_seen'])
    return rows[:n_total]


def gen_env_b_proc(rng: random.Random, n_total: int = 4000) -> list[dict[str, object]]:
    nodes = [f"srv-b-{i:02d}" for i in range(1, 31)]
    accounts = [f"emp{i:03d}" for i in range(1, 71)] + ["svc_ci", "svc_deploy"]
    rows: list[dict[str, object]] = []
    for i in range(n_total - 420):
        ext = rng.choice(["log", "cfg", "json", "tmp", "txt"])
        rows.append(
            {
                "event_ts": ts_for(240000 + i),
                "node": rng.choice(nodes),
                "account": rng.choice(accounts),
                "proc": rng.choice(["python", "bash", "java", "systemd", "nginx", "pwsh"]),
                "parent": rng.choice(["systemd", "bash", "sshd", "cron"]),
                "file_target": f"{rng.choice(['/var/tmp','/srv/share','/home/shared','/opt/app/data'])}/obj_{i:05d}.{ext}",
                "action": rng.choice(["WRITE", "RENAME", "CHMOD"]),
                "size_delta": rng.randint(-20, 70000),
                "shannon": round(rng.uniform(2.0, 6.4), 2),
                "file_ext": ext,
                "hash_sha256": maybe_blank(rng, f"h{i:064x}"[-64:], 0.35),
                "label": 0,
            }
        )
    start = 240000 + (n_total - 420)
    for j in range(420):
        ext = rng.choice(["enc", "lock", "crypt"])
        rows.append(
            {
                "event_ts": ts_for(start + j),
                "node": nodes[j % len(nodes)],
                "account": "emp007",
                "proc": "encd",
                "parent": "bash",
                "file_target": f"/srv/share/finance/doc_{j:05d}.{ext}",
                "action": "RENAME" if j % 4 else "WRITE",
                "size_delta": rng.randint(25000, 1200000),
                "shannon": round(rng.uniform(7.0, 8.0), 2),
                "file_ext": ext,
                "hash_sha256": maybe_blank(rng, f"m{j:063x}"[-64:], 0.55),
                "label": 1,
            }
        )
    return rows


def generate(seed: int) -> list[Path]:
    rng = random.Random(seed)
    root = Path(__file__).resolve().parent.parent
    raw_a = root / "data" / "raw" / "envA"
    raw_b = root / "data" / "raw" / "envB"
    outputs = [
        (raw_a / "auth_envA.csv", ["ts", "user", "src_ip", "dst_host", "auth_method", "result", "label"], gen_env_a_auth(rng)),
        (raw_a / "flow_envA.csv", ["ts", "src_ip", "dst_ip", "src_port", "dst_port", "proto", "bytes_out", "bytes_in", "direction", "label"], gen_env_a_flow(rng)),
        (raw_a / "procfile_envA.csv", ["ts", "host", "user", "process_name", "parent_process", "file_path", "op", "bytes_written", "entropy", "ext", "label"], gen_env_a_proc(rng)),
        (raw_b / "auth_envB.csv", ["event_time", "acct", "client_ip", "host", "proto", "outcome", "device_zone", "label"], gen_env_b_auth(rng)),
        (raw_b / "flow_envB.csv", ["time_seen", "client", "server", "dport", "l4", "tx_bytes", "rx_bytes", "conn_state", "segment", "label"], gen_env_b_flow(rng)),
        (raw_b / "procfile_envB.csv", ["event_ts", "node", "account", "proc", "parent", "file_target", "action", "size_delta", "shannon", "file_ext", "hash_sha256", "label"], gen_env_b_proc(rng)),
    ]
    written = []
    for out_path, cols, rows in outputs:
        write_csv(out_path, cols, rows)
        written.append(out_path)
    return written


def main() -> None:
    args = build_parser().parse_args()
    outputs = generate(args.seed)
    total_rows = 0
    for p in outputs:
        with p.open("r", encoding="utf-8") as f:
            count = sum(1 for _ in f) - 1
        total_rows += count
        print(f"wrote {p} ({count} rows)")
    print(f"done seed={args.seed} total_rows={total_rows}")


if __name__ == "__main__":
    main()
