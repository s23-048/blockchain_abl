"""
Educational Hash-Linked Blockchain Ledger.

IMPORTANT: This is an educational hash-linked ledger built for academic
demonstration of Paxos consensus finality. It is NOT native Hyperledger Fabric's
ledger (upstream bta-blockchain uses Hyperledger Fabric v2.x with etcdraft).
"""

import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional

from bta_adapter import format_bta_transaction, utc_rfc3339


@dataclass
class Block:
    index: int
    transaction_data: str
    bta_metadata: Dict[str, Any]
    timestamp: str
    previous_hash: str
    current_hash: str
    proposal_number: int
    consensus_status: str
    accepted_by: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_block_hash(
    index: int,
    transaction_data: str,
    timestamp: str,
    previous_hash: str,
    proposal_number: int,
) -> str:
    """Compute deterministic SHA-256 hash for a block."""
    payload = json.dumps(
        {
            "index": index,
            "transaction_data": transaction_data,
            "timestamp": timestamp,
            "previous_hash": previous_hash,
            "proposal_number": proposal_number,
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class EducationalBlockchain:
    """Append-only educational ledger that commits blocks only after Paxos quorum."""

    def __init__(self) -> None:
        self.blocks: List[Block] = []
        self._create_genesis_block()

    def _create_genesis_block(self) -> None:
        ts = utc_rfc3339()
        prev = "0" * 64
        tx = "Genesis Block — BTA Educational Paxos Ledger"
        bta_meta = format_bta_transaction(tx, creator_msp="OrdererBtaKilroyMSP", channel="syschannel")
        block_hash = compute_block_hash(0, tx, ts, prev, 0)
        self.blocks.append(
            Block(
                index=0,
                transaction_data=tx,
                bta_metadata=bta_meta,
                timestamp=ts,
                previous_hash=prev,
                current_hash=block_hash,
                proposal_number=0,
                consensus_status="GENESIS",
                accepted_by=[],
            )
        )

    @property
    def next_height(self) -> int:
        return len(self.blocks)

    @property
    def committed_count(self) -> int:
        # Exclude genesis block #0 when counting consensus-committed blocks
        return max(0, len(self.blocks) - 1)

    def get_block(self, height: int) -> Optional[Block]:
        if 0 <= height < len(self.blocks):
            return self.blocks[height]
        return None

    def commit_block(
        self,
        height: int,
        transaction_data: str,
        proposal_number: int,
        accepted_by: List[str],
        required_quorum: int = 3,
    ) -> Block:
        """Commit a consensus-chosen block at exact height.

        Enforces:
          1. Majority quorum reached (len(accepted_by) >= required_quorum)
          2. No duplicate or conflicting block at an existing height
          3. Sequential chain linkage via previous_hash
        """
        if len(accepted_by) < required_quorum:
            raise ValueError(
                f"Cannot commit block without majority quorum: {len(accepted_by)} < {required_quorum}"
            )
        if not transaction_data or not transaction_data.strip():
            raise ValueError("Cannot commit an empty transaction value")
        if height < len(self.blocks):
            raise ValueError(
                f"Conflict/Duplicate prevented: block height #{height} already committed"
            )
        if height != len(self.blocks):
            raise ValueError(
                f"Invalid block height #{height}; expected #{len(self.blocks)}"
            )

        prev_block = self.blocks[-1]
        ts = utc_rfc3339()
        bta_meta = format_bta_transaction(transaction_data)
        block_hash = compute_block_hash(
            height, transaction_data, ts, prev_block.current_hash, proposal_number
        )
        block = Block(
            index=height,
            transaction_data=transaction_data,
            bta_metadata=bta_meta,
            timestamp=ts,
            previous_hash=prev_block.current_hash,
            current_hash=block_hash,
            proposal_number=proposal_number,
            consensus_status="COMMITTED",
            accepted_by=list(accepted_by),
        )
        self.blocks.append(block)
        return block

    def is_chain_valid(self) -> bool:
        for i in range(1, len(self.blocks)):
            curr = self.blocks[i]
            prev = self.blocks[i - 1]
            if curr.previous_hash != prev.current_hash:
                return False
            expected = compute_block_hash(
                curr.index,
                curr.transaction_data,
                curr.timestamp,
                curr.previous_hash,
                curr.proposal_number,
            )
            if curr.current_hash != expected:
                return False
        return True

    def to_list(self) -> List[Dict[str, Any]]:
        return [b.to_dict() for b in self.blocks]
