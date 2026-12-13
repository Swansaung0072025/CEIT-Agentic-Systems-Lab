"""Entry point for a single Raft node process.

Usage:
    python raft_node.py --id node-1 --port 9101 \
        --peers node-2:127.0.0.1:9102,node-3:127.0.0.1:9103 \
        --data ../../data/projects/08-distributed-chaos-lab/nodes

Each node is a real, independent OS process speaking TCP to its peers — this is
not one process pretending to be many.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))

from raft.node import RaftNode  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [raft-%(name)s] %(message)s",
)


def parse_peers(value: str) -> dict[str, tuple[str, int]]:
    peers: dict[str, tuple[str, int]] = {}
    for item in value.split(","):
        item = item.strip()
        if not item:
            continue
        node_id, _, addr = item.partition(":")
        host, _, port_s = addr.rpartition(":")
        peers[node_id.strip()] = (host.strip(), int(port_s))
    return peers


def main() -> None:
    parser = argparse.ArgumentParser(description="CEIT Raft node")
    parser.add_argument("--id", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--peers", default="")
    parser.add_argument("--data", required=True)
    args = parser.parse_args()

    peers = parse_peers(args.peers)
    data_dir = Path(args.data)
    (data_dir).mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(data_dir / "node.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [raft-%(name)s] %(message)s",
    )

    node = RaftNode(
        node_id=args.id,
        host=args.host,
        port=args.port,
        peers=peers,
        data_dir=data_dir,
    )
    try:
        node.run_forever()
    except KeyboardInterrupt:
        node.stop()


if __name__ == "__main__":
    main()