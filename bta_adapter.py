"""
Upstream BTA Blockchain Schema & Topology Adapter.

Reuses and adapts permissioned organization definitions and chaincode payload
conventions from https://github.com/kilroyblockchain/bta-blockchain
(commit b3193c6f574e916d6f86801ff7748168260fd61a, Apache License 2.0):
  - bta-network/channel-config/configtx.yaml (5 peer organizations)
  - bta-chaincode/project/project.go (Response, status codes, RFC3339 UTC time)

Note: Upstream bta-blockchain uses Hyperledger Fabric etcdraft ordering, NOT Paxos.
This adapter maps the 5 upstream permissioned peer organizations as Acceptor nodes
in an educational Paxos simulator and formats transactions cleanly for display.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List

# Status codes mirrored from bta-chaincode/project/project.go
OK = 200
BAD_REQUEST = 400
NOT_FOUND = 404
CONFLICT = 409
INTERNAL_SERVER_ERROR = 500

# Five permissioned organizations from bta-network/channel-config/configtx.yaml
BTA_PEER_ORGANIZATIONS: List[Dict[str, Any]] = [
    {
        "acceptor_id": 1,
        "node_id": "acceptor-1",
        "label": "Acceptor 1",
        "org_name": "PeerO1SuperAdminBtaKilroyMSP",
        "host": "peer0.o1-super-admin.bta.kilroy",
        "port": 7051,
        "role_tag": "SuperAdmin",
    },
    {
        "acceptor_id": 2,
        "node_id": "acceptor-2",
        "label": "Acceptor 2",
        "org_name": "PeerO2AdminBtaKilroyMSP",
        "host": "peer0.o2-admin.bta.kilroy",
        "port": 7061,
        "role_tag": "Admin",
    },
    {
        "acceptor_id": 3,
        "node_id": "acceptor-3",
        "label": "Acceptor 3",
        "org_name": "PeerO3ShBtaKilroyMSP",
        "host": "peer0.o3-sh.bta.kilroy",
        "port": 7071,
        "role_tag": "Stakeholder",
    },
    {
        "acceptor_id": 4,
        "node_id": "acceptor-4",
        "label": "Acceptor 4",
        "org_name": "PeerO4MLOpsBtaKilroyMSP",
        "host": "peer0.o4-mlops.bta.kilroy",
        "port": 7081,
        "role_tag": "MLOps",
    },
    {
        "acceptor_id": 5,
        "node_id": "acceptor-5",
        "label": "Acceptor 5",
        "org_name": "PeerO5AIEngineerBtaKilroyMSP",
        "host": "peer0.o5-ai-engineer.bta.kilroy",
        "port": 7091,
        "role_tag": "AIEngineer",
    },
]


def utc_rfc3339() -> str:
    """Return UTC timestamp string matching GetTxDateTimeString in project.go."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def bta_response(status_code: int, message: str, result: Any = None) -> Dict[str, Any]:
    """Return structured response matching Response struct in project.go."""
    return {
        "statusCode": status_code,
        "message": message,
        "result": result,
    }


def format_bta_transaction(
    raw_value: str,
    creator_msp: str = "PeerO1SuperAdminBtaKilroyMSP",
    channel: str = "c1channel",
) -> Dict[str, Any]:
    """Wrap a user transaction in a lightweight BTA-inspired metadata envelope."""
    return {
        "payload": raw_value.strip(),
        "channel": channel,
        "creatorMSP": creator_msp,
        "recordDate": utc_rfc3339(),
    }
