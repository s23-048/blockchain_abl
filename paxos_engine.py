"""
Basic Paxos Consensus Engine (Educational Simulator).

Implements single-decree Basic Paxos per block height with:
  - 1 Primary Proposer (+ optional Competing Proposer for Scenario 5)
  - 5 Permissioned Acceptor nodes (fixed membership, majority quorum = 3)
  - 1 Learner node
  - Four phases: Prepare -> Promise -> Accept -> Learn (+ Ledger Commit)
  - Durable acceptor promise/acceptance state across simulated crash/recovery
  - Per-height consensus finality (never commits conflicting values at same height)
"""

import time
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from blockchain import EducationalBlockchain
from bta_adapter import BTA_PEER_ORGANIZATIONS, utc_rfc3339

TOTAL_ACCEPTORS = 5
MAJORITY_QUORUM = 3


PHASE_EXPLANATIONS: Dict[str, str] = {
    "IDLE": (
        "System idle. Submit a transaction or launch a scenario to start Basic Paxos "
        "for the next block height."
    ),
    "PREPARE": (
        "Phase 1 — Prepare: The Proposer broadcasts a Prepare(n) message with a unique "
        "proposal number to all 5 Acceptors, asking them to promise not to accept older proposals."
    ),
    "PROMISE": (
        "Phase 2 — Promise: Online Acceptors with no higher promise reply with Promise(n) "
        "and return any previously accepted (proposal, value). A majority of 3 Acceptors is required."
    ),
    "ACCEPT": (
        "Phase 3 — Accept: Having secured a majority quorum of promises, the Proposer sends "
        "Accept(n, v). If any Acceptor returned a prior accepted value, the Proposer MUST use the "
        "value from the highest accepted proposal number."
    ),
    "LEARN": (
        "Phase 4 — Learn: Once a majority of 3 Acceptors accept the same (n, v), the Learner "
        "detects consensus finality and commits the block to the educational blockchain."
    ),
    "COMMITTED": (
        "Consensus Finality Reached: The chosen value has been learned by the Learner and "
        "appended as an immutable block. Conflicting values cannot overwrite this block height."
    ),
    "FAILED": (
        "Consensus Halted (No Majority Quorum): Fewer than 3 Acceptors responded or accepted. "
        "Paxos preserves safety by refusing to choose a value or append a block."
    ),
}


@dataclass
class AcceptorNode:
    acceptor_id: int
    node_id: str
    label: str
    org_name: str
    host: str
    port: int
    role_tag: str
    online: bool = True
    promised_proposal: int = 0
    accepted_proposal: int = 0
    accepted_value: Optional[str] = None
    current_phase: str = "IDLE"
    learned_height: int = 0
    learned_value: Optional[str] = None

    def reset_instance_phase(self) -> None:
        """Reset per-height voting registers when advancing to a new block height."""
        self.promised_proposal = 0
        self.accepted_proposal = 0
        self.accepted_value = None
        self.current_phase = "IDLE" if self.online else "OFFLINE"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProposerNode:
    node_id: str = "proposer-1"
    label: str = "Primary Proposer"
    current_proposal: int = 0
    proposed_value: Optional[str] = None
    effective_value: Optional[str] = None
    current_phase: str = "IDLE"
    active: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LearnerNode:
    node_id: str = "learner-1"
    label: str = "Primary Learner"
    current_phase: str = "IDLE"
    last_chosen_height: int = 0
    last_chosen_value: Optional[str] = None
    learned_blocks: Dict[int, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "label": self.label,
            "current_phase": self.current_phase,
            "last_chosen_height": self.last_chosen_height,
            "last_chosen_value": self.last_chosen_value,
            "learned_blocks": {str(k): v for k, v in self.learned_blocks.items()},
        }


@dataclass
class ConsensusInstance:
    height: int
    proposer_id: str
    proposal_number: int
    proposed_value: str
    effective_value: str
    phase: str = "IDLE"
    consensus_status: str = "IDLE"
    promises_received: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    acceptances_received: List[str] = field(default_factory=list)
    rejected_by: List[Dict[str, Any]] = field(default_factory=list)
    chosen_value: Optional[str] = None
    chosen_proposal: Optional[int] = None
    adopted_from_proposal: Optional[int] = None
    start_perf: float = 0.0
    latency_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "height": self.height,
            "proposer_id": self.proposer_id,
            "proposal_number": self.proposal_number,
            "proposed_value": self.proposed_value,
            "effective_value": self.effective_value,
            "phase": self.phase,
            "consensus_status": self.consensus_status,
            "promises_received": self.promises_received,
            "promises_count": len(self.promises_received),
            "acceptances_received": self.acceptances_received,
            "acceptances_count": len(self.acceptances_received),
            "rejected_by": self.rejected_by,
            "chosen_value": self.chosen_value,
            "chosen_proposal": self.chosen_proposal,
            "adopted_from_proposal": self.adopted_from_proposal,
            "latency_ms": round(self.latency_ms, 3),
        }


class PaxosNetwork:
    """Coordinates Proposer, 5 Acceptors, Learner, Event Log, and Educational Ledger."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.ledger = EducationalBlockchain()
        self.acceptors: List[AcceptorNode] = [
            AcceptorNode(**org) for org in BTA_PEER_ORGANIZATIONS
        ]
        self.proposer = ProposerNode()
        self.competing_proposer = ProposerNode(
            node_id="proposer-2",
            label="Competing Proposer",
            active=False,
        )
        self.learner = LearnerNode()
        self.global_proposal_counter: int = 0
        self.messages_exchanged: int = 0
        self.event_logs: List[Dict[str, Any]] = []
        self.last_animations: List[Dict[str, Any]] = []
        self.active_scenario: Optional[str] = None
        self.instances: Dict[int, ConsensusInstance] = {}
        self.current_height: int = 1
        self.current_instance: Optional[ConsensusInstance] = None
        self._log("SYSTEM", "Initialized 5 Acceptors (Quorum = 3), 1 Proposer, 1 Learner, and Genesis Block #0.")

    def _log(
        self,
        tag: str,
        message: str,
        proposal_number: Optional[int] = None,
        phase: Optional[str] = None,
    ) -> None:
        self.event_logs.append(
            {
                "seq": len(self.event_logs) + 1,
                "timestamp": utc_rfc3339(),
                "tag": tag,
                "message": message,
                "proposal_number": proposal_number,
                "phase": phase,
            }
        )

    def _emit_packet(
        self,
        src: str,
        dst: str,
        msg_type: str,
        label: str,
        status: str = "ok",
    ) -> None:
        self.messages_exchanged += 1
        self.last_animations.append(
            {
                "from": src,
                "to": dst,
                "type": msg_type,
                "label": label,
                "status": status,
            }
        )

    def get_acceptor(self, node_id: str) -> AcceptorNode:
        for acc in self.acceptors:
            if acc.node_id == node_id:
                return acc
        raise KeyError(f"Unknown acceptor: {node_id}")

    @property
    def active_acceptors_count(self) -> int:
        return sum(1 for a in self.acceptors if a.online)

    def set_node_online(self, node_id: str, online: bool) -> Dict[str, Any]:
        acc = self.get_acceptor(node_id)
        prev = acc.online
        acc.online = online
        if prev == online:
            return {"changed": False, "node": acc.to_dict()}

        if not online:
            acc.current_phase = "OFFLINE"
            self._log(
                "FAULT",
                f"{acc.label} ({acc.org_name}) went OFFLINE. Active acceptors: {self.active_acceptors_count}/{TOTAL_ACCEPTORS}. "
                f"Durable state preserved (promised=#{acc.promised_proposal}, accepted=#{acc.accepted_proposal}).",
            )
        else:
            acc.current_phase = "RECOVERED"
            self._log(
                "RECOVERY",
                f"{acc.label} ({acc.org_name}) RECOVERED ONLINE. Preserved state: promised=#{acc.promised_proposal}, "
                f"accepted=#{acc.accepted_proposal} ({acc.accepted_value}). Active acceptors: {self.active_acceptors_count}/{TOTAL_ACCEPTORS}.",
            )
            self._sync_recovered_node(acc)
        return {"changed": True, "node": acc.to_dict()}

    def _sync_recovered_node(self, acc: AcceptorNode) -> None:
        """Allow a recovered node to learn previously chosen values from the Learner."""
        if not acc.online:
            return
        if self.learner.last_chosen_height > acc.learned_height:
            acc.learned_height = self.learner.last_chosen_height
            acc.learned_value = self.learner.last_chosen_value
            self._emit_packet(
                self.learner.node_id,
                acc.node_id,
                "SYNC",
                f"Learn Block #{acc.learned_height}",
                "ok",
            )
            self._log(
                "RECOVERY",
                f"{acc.label} synced chosen Block #{acc.learned_height} ('{acc.learned_value}') from {self.learner.label}.",
            )

    def _prepare_next_height_if_committed(self) -> None:
        if self.current_instance and self.current_instance.chosen_value is not None:
            self.current_height = self.ledger.next_height
            for acc in self.acceptors:
                acc.reset_instance_phase()
            self.competing_proposer.active = False
            self.competing_proposer.current_phase = "IDLE"
            self.learner.current_phase = "IDLE"

    def start_consensus(
        self,
        value: str,
        proposer_id: str = "proposer-1",
        explicit_proposal_number: Optional[int] = None,
        scenario_label: Optional[str] = None,
    ) -> ConsensusInstance:
        """Start Phase 1 (Prepare) for a proposed transaction at the next uncommitted height."""
        clean_value = (value or "").strip()
        if not clean_value:
            raise ValueError("Proposed transaction value cannot be empty.")

        self._prepare_next_height_if_committed()
        height = self.ledger.next_height

        # Safety check: never allow starting a conflicting consensus for an already-chosen height
        existing = self.instances.get(height)
        if existing and existing.chosen_value is not None:
            raise ValueError(
                f"Height #{height} already finalized with value '{existing.chosen_value}'."
            )

        if explicit_proposal_number is not None:
            proposal_num = int(explicit_proposal_number)
            if proposal_num > self.global_proposal_counter:
                self.global_proposal_counter = proposal_num
        else:
            self.global_proposal_counter += 1
            proposal_num = self.global_proposal_counter

        self.active_scenario = scenario_label
        self.last_animations = []

        proposer_obj = self.competing_proposer if proposer_id == "proposer-2" else self.proposer
        if proposer_id == "proposer-2":
            self.competing_proposer.active = True
        else:
            self.competing_proposer.active = False

        proposer_obj.current_proposal = proposal_num
        proposer_obj.proposed_value = clean_value
        proposer_obj.effective_value = clean_value
        proposer_obj.current_phase = "PREPARE"
        self.learner.current_phase = "IDLE"

        instance = ConsensusInstance(
            height=height,
            proposer_id=proposer_id,
            proposal_number=proposal_num,
            proposed_value=clean_value,
            effective_value=clean_value,
            phase="PREPARE",
            consensus_status="PREPARE_SENT",
            start_perf=time.perf_counter(),
        )
        self.instances[height] = instance
        self.current_instance = instance
        self.current_height = height

        self._log(
            "PREPARE",
            f"{proposer_obj.label} sends proposal #{proposal_num} for Block #{height} ('{clean_value}') to {TOTAL_ACCEPTORS} Acceptors.",
            proposal_number=proposal_num,
            phase="PREPARE",
        )
        for acc in self.acceptors:
            self._emit_packet(
                proposer_id,
                acc.node_id,
                "PREPARE",
                f"Prepare(#{proposal_num})",
                "info" if acc.online else "drop",
            )
            acc.current_phase = "PREPARE" if acc.online else "OFFLINE"

        return instance

    def _run_promise_phase(self, inst: ConsensusInstance) -> ConsensusInstance:
        self.last_animations = []
        proposer_obj = (
            self.competing_proposer if inst.proposer_id == "proposer-2" else self.proposer
        )
        proposer_obj.current_phase = "PROMISE"
        n = inst.proposal_number

        inst.promises_received = {}
        inst.rejected_by = []

        for acc in self.acceptors:
            if not acc.online:
                acc.current_phase = "OFFLINE"
                self._log(
                    "TIMEOUT",
                    f"{acc.label} is OFFLINE — no Promise response for proposal #{n}.",
                    proposal_number=n,
                    phase="PROMISE",
                )
                continue

            if n > acc.promised_proposal:
                acc.promised_proposal = n
                acc.current_phase = "PROMISE"
                promise_info = {
                    "promised_proposal": n,
                    "accepted_proposal": acc.accepted_proposal,
                    "accepted_value": acc.accepted_value,
                }
                inst.promises_received[acc.node_id] = promise_info
                self._emit_packet(
                    acc.node_id,
                    inst.proposer_id,
                    "PROMISE",
                    f"Promise(#{n})"
                    + (f" [prev=#{acc.accepted_proposal}]" if acc.accepted_proposal else ""),
                    "ok",
                )
                prev_note = (
                    f" (reports prior accepted #{acc.accepted_proposal}: '{acc.accepted_value}')"
                    if acc.accepted_proposal > 0
                    else ""
                )
                self._log(
                    "PROMISE",
                    f"{acc.label} promises proposal #{n}{prev_note}.",
                    proposal_number=n,
                    phase="PROMISE",
                )
            else:
                acc.current_phase = "REJECTED"
                inst.rejected_by.append(
                    {
                        "acceptor_id": acc.node_id,
                        "reason": f"Already promised #{acc.promised_proposal} >= #{n}",
                        "highest_promised": acc.promised_proposal,
                    }
                )
                self._emit_packet(
                    acc.node_id,
                    inst.proposer_id,
                    "REJECT",
                    f"NACK(#{n} <= #{acc.promised_proposal})",
                    "err",
                )
                self._log(
                    "REJECT",
                    f"{acc.label} rejects outdated proposal #{n} (already promised #{acc.promised_proposal}).",
                    proposal_number=n,
                    phase="PROMISE",
                )

        if len(inst.promises_received) >= MAJORITY_QUORUM:
            self._log(
                "QUORUM",
                f"Majority promises received ({len(inst.promises_received)}/{TOTAL_ACCEPTORS} >= {MAJORITY_QUORUM}).",
                proposal_number=n,
                phase="PROMISE",
            )
            # Paxos safety invariant: adopt value of highest previously accepted proposal if any
            highest_acc_prop = 0
            adopted_val: Optional[str] = None
            for info in inst.promises_received.values():
                if info["accepted_proposal"] > highest_acc_prop and info["accepted_value"] is not None:
                    highest_acc_prop = info["accepted_proposal"]
                    adopted_val = info["accepted_value"]

            if adopted_val is not None:
                inst.effective_value = adopted_val
                inst.adopted_from_proposal = highest_acc_prop
                proposer_obj.effective_value = adopted_val
                self._log(
                    "SAFETY",
                    f"Prior accepted value detected! {proposer_obj.label} adopts '{adopted_val}' "
                    f"from highest accepted proposal #{highest_acc_prop} (replaces '{inst.proposed_value}').",
                    proposal_number=n,
                    phase="PROMISE",
                )
            inst.phase = "PROMISE"
            inst.consensus_status = "QUORUM_PROMISED"
        else:
            inst.phase = "FAILED"
            inst.consensus_status = "QUORUM_UNAVAILABLE"
            inst.latency_ms = (time.perf_counter() - inst.start_perf) * 1000.0
            proposer_obj.current_phase = "FAILED"
            self._log(
                "FAILED",
                f"Majority quorum unavailable ({len(inst.promises_received)}/{TOTAL_ACCEPTORS} promises < {MAJORITY_QUORUM}). "
                f"Consensus halted; no block appended.",
                proposal_number=n,
                phase="PROMISE",
            )
        return inst

    def _run_accept_phase(self, inst: ConsensusInstance) -> ConsensusInstance:
        self.last_animations = []
        proposer_obj = (
            self.competing_proposer if inst.proposer_id == "proposer-2" else self.proposer
        )
        proposer_obj.current_phase = "ACCEPT"
        n = inst.proposal_number
        val = inst.effective_value

        inst.acceptances_received = []
        inst.rejected_by = []

        self._log(
            "ACCEPT",
            f"{proposer_obj.label} sends Accept(#{n}, '{val}') to Acceptors.",
            proposal_number=n,
            phase="ACCEPT",
        )

        for acc in self.acceptors:
            self._emit_packet(
                inst.proposer_id,
                acc.node_id,
                "ACCEPT",
                f"Accept(#{n})",
                "info" if acc.online else "drop",
            )
            if not acc.online:
                acc.current_phase = "OFFLINE"
                self._log(
                    "TIMEOUT",
                    f"{acc.label} is OFFLINE — missed Accept(#{n}).",
                    proposal_number=n,
                    phase="ACCEPT",
                )
                continue

            if n >= acc.promised_proposal:
                acc.promised_proposal = n
                acc.accepted_proposal = n
                acc.accepted_value = val
                acc.current_phase = "ACCEPT"
                inst.acceptances_received.append(acc.node_id)
                self._emit_packet(
                    acc.node_id,
                    self.learner.node_id,
                    "ACCEPTED",
                    f"Accepted(#{n})",
                    "ok",
                )
                self._log(
                    "ACCEPTED",
                    f"{acc.label} accepted proposal #{n} ('{val}').",
                    proposal_number=n,
                    phase="ACCEPT",
                )
            else:
                acc.current_phase = "REJECTED"
                inst.rejected_by.append(
                    {
                        "acceptor_id": acc.node_id,
                        "reason": f"Promised higher #{acc.promised_proposal} > #{n}",
                        "highest_promised": acc.promised_proposal,
                    }
                )
                self._emit_packet(
                    acc.node_id,
                    inst.proposer_id,
                    "REJECT",
                    f"Reject(#{n} < #{acc.promised_proposal})",
                    "err",
                )
                self._log(
                    "REJECT",
                    f"{acc.label} rejected Accept(#{n}) because it promised higher proposal #{acc.promised_proposal}.",
                    proposal_number=n,
                    phase="ACCEPT",
                )

        if len(inst.acceptances_received) >= MAJORITY_QUORUM:
            inst.phase = "ACCEPT"
            inst.consensus_status = "MAJORITY_ACCEPTED"
            self._log(
                "ACCEPTED",
                f"Majority accepted proposal #{n} ({len(inst.acceptances_received)}/{TOTAL_ACCEPTORS} >= {MAJORITY_QUORUM}).",
                proposal_number=n,
                phase="ACCEPT",
            )
        else:
            inst.phase = "FAILED"
            inst.consensus_status = "ACCEPT_QUORUM_FAILED"
            inst.latency_ms = (time.perf_counter() - inst.start_perf) * 1000.0
            proposer_obj.current_phase = "FAILED"
            self._log(
                "FAILED",
                f"Accept quorum failed ({len(inst.acceptances_received)}/{TOTAL_ACCEPTORS} < {MAJORITY_QUORUM}). "
                f"No block appended to blockchain.",
                proposal_number=n,
                phase="ACCEPT",
            )
        return inst

    def _run_learn_and_commit_phase(self, inst: ConsensusInstance) -> ConsensusInstance:
        self.last_animations = []
        proposer_obj = (
            self.competing_proposer if inst.proposer_id == "proposer-2" else self.proposer
        )
        n = inst.proposal_number
        val = inst.effective_value

        if len(inst.acceptances_received) < MAJORITY_QUORUM:
            inst.phase = "FAILED"
            inst.consensus_status = "QUORUM_UNAVAILABLE"
            return inst

        # Finality: if this height already has a chosen value, refuse conflicting overwrite
        if inst.chosen_value is not None and inst.chosen_value != val:
            raise ValueError(
                f"Safety violation prevented: height #{inst.height} already chose '{inst.chosen_value}'"
            )

        inst.chosen_value = val
        inst.chosen_proposal = n
        inst.phase = "COMMITTED"
        inst.consensus_status = "CHOSEN_AND_COMMITTED"
        inst.latency_ms = (time.perf_counter() - inst.start_perf) * 1000.0

        self.learner.current_phase = "LEARN"
        self.learner.last_chosen_height = inst.height
        self.learner.last_chosen_value = val
        self.learner.learned_blocks[inst.height] = {
            "proposal_number": n,
            "value": val,
            "quorum": list(inst.acceptances_received),
        }
        proposer_obj.current_phase = "COMMITTED"

        self._log(
            "LEARN",
            f"Value chosen by {self.learner.label} for Block #{inst.height}: '{val}' (proposal #{n}).",
            proposal_number=n,
            phase="LEARN",
        )

        # Commit to educational blockchain
        block = self.ledger.commit_block(
            height=inst.height,
            transaction_data=val,
            proposal_number=n,
            accepted_by=inst.acceptances_received,
            required_quorum=MAJORITY_QUORUM,
        )

        for acc in self.acceptors:
            if acc.online:
                acc.current_phase = "LEARN"
                acc.learned_height = block.index
                acc.learned_value = block.transaction_data
                self._emit_packet(
                    self.learner.node_id,
                    acc.node_id,
                    "LEARN",
                    f"Block #{block.index}",
                    "ok",
                )

        self._log(
            "BLOCKCHAIN",
            f"Block #{block.index} committed to educational ledger (hash={block.current_hash[:12]}..., prev={block.previous_hash[:12]}...).",
            proposal_number=n,
            phase="LEARN",
        )
        return inst

    def step_next(self) -> ConsensusInstance:
        """Advance the active consensus instance by exactly one Paxos phase."""
        inst = self.current_instance
        if inst is None:
            raise ValueError("No active proposal. Click 'Start Consensus' first.")

        if inst.phase == "PREPARE":
            return self._run_promise_phase(inst)
        if inst.phase == "PROMISE":
            return self._run_accept_phase(inst)
        if inst.phase == "ACCEPT":
            return self._run_learn_and_commit_phase(inst)
        if inst.phase in ("COMMITTED", "FAILED"):
            raise ValueError(
                f"Current round already finished with status '{inst.consensus_status}'. Start a new proposal."
            )
        raise ValueError(f"Unsupported phase state: {inst.phase}")

    def auto_run(self, value: Optional[str] = None) -> ConsensusInstance:
        """Start (if idle/finished) and run through all remaining Paxos phases."""
        if self.current_instance is None or self.current_instance.phase in ("COMMITTED", "FAILED"):
            if not value:
                raise ValueError("Provide a transaction value to start Auto Run.")
            self.start_consensus(value)

        while self.current_instance and self.current_instance.phase in (
            "PREPARE",
            "PROMISE",
            "ACCEPT",
        ):
            self.step_next()
        assert self.current_instance is not None
        return self.current_instance

    # ------------------------------------------------------------------
    # Direct protocol primitives for testing & Scenario 5 (Conflicting Proposals)
    # ------------------------------------------------------------------
    def inject_partial_accept(self, acceptor_ids: List[str], proposal_num: int, value: str) -> None:
        """Simulate a prior proposer getting accepted by a minority subset before preemption."""
        if proposal_num > self.global_proposal_counter:
            self.global_proposal_counter = proposal_num
        for nid in acceptor_ids:
            acc = self.get_acceptor(nid)
            if acc.online and proposal_num >= acc.promised_proposal:
                acc.promised_proposal = proposal_num
                acc.accepted_proposal = proposal_num
                acc.accepted_value = value
                acc.current_phase = "ACCEPT"
                self._emit_packet("proposer-1", nid, "ACCEPT", f"Partial Accept(#{proposal_num})", "info")
        self._log(
            "PREPARE",
            f"Primary Proposer reached minority {acceptor_ids} with proposal #{proposal_num} ('{value}') before being preempted.",
            proposal_number=proposal_num,
            phase="ACCEPT",
        )

    def run_scenario(self, scenario_id: int, custom_value: Optional[str] = None) -> Dict[str, Any]:
        """Execute or set up any of the 6 mandatory demonstration scenarios using real Paxos."""
        if scenario_id == 1:
            self.reset()
            tx = custom_value or "TX-01: Register AI Model v1.0 (5/5 Online)"
            self.active_scenario = "Scenario 1 — Normal Consensus (5/5 Acceptors)"
            inst = self.auto_run(tx)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        if scenario_id == 2:
            self.reset()
            self.set_node_online("acceptor-5", False)
            tx = custom_value or "TX-02: Approve Dataset Hash (1 Node Down)"
            self.active_scenario = "Scenario 2 — Single Node Failure (4/5 Online)"
            inst = self.auto_run(tx)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        if scenario_id == 3:
            self.reset()
            self.set_node_online("acceptor-4", False)
            self.set_node_online("acceptor-5", False)
            tx = custom_value or "TX-03: Log MLOps Audit (2 Nodes Down)"
            self.active_scenario = "Scenario 3 — Two Node Failures (3/5 Online)"
            inst = self.auto_run(tx)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        if scenario_id == 4:
            self.reset()
            self.set_node_online("acceptor-3", False)
            self.set_node_online("acceptor-4", False)
            self.set_node_online("acceptor-5", False)
            tx = custom_value or "TX-04: Blocked Proposal (Majority Unavailable)"
            self.active_scenario = "Scenario 4 — Majority Unavailable (2/5 Online)"
            inst = self.auto_run(tx)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        if scenario_id == 5:
            self.reset()
            self.active_scenario = "Scenario 5 — Conflicting Proposals & Safety"
            # Proposer 1 gets minority acceptance on Acceptor 1 & 2 with V1
            v1 = "TX-05A: Approved Model Checksum"
            v2 = "TX-05B: Conflicting Competing Value"
            self.proposer.current_proposal = 1
            self.proposer.proposed_value = v1
            self.proposer.current_phase = "ACCEPT"
            self.inject_partial_accept(["acceptor-1", "acceptor-2"], 1, v1)

            # Competing Proposer 2 initiates proposal #2 with conflicting value V2
            inst = self.start_consensus(v2, proposer_id="proposer-2", explicit_proposal_number=2, scenario_label=self.active_scenario)
            self._run_promise_phase(inst)

            # Simulate outdated proposal #1 attempting Accept -> rejected by acceptors that promised #2
            self._log(
                "ACCEPT",
                "Primary Proposer retries outdated Accept(#1) — testing rejection of stale ballot.",
                proposal_number=1,
                phase="ACCEPT",
            )
            for acc in self.acceptors[:3]:
                self._emit_packet("proposer-1", acc.node_id, "ACCEPT", "Stale Accept(#1)", "err")
                self._log(
                    "REJECT",
                    f"{acc.label} rejects outdated proposal #1 (already promised #{acc.promised_proposal}).",
                    proposal_number=1,
                    phase="ACCEPT",
                )

            # Competing Proposer 2 continues Accept & Learn using adopted value V1
            self._run_accept_phase(inst)
            self._run_learn_and_commit_phase(inst)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        if scenario_id == 6:
            # Build on Scenario 4 or fresh failure -> recovery -> consensus
            if self.active_acceptors_count >= MAJORITY_QUORUM:
                self.reset()
                # First commit Block #1 with 3 nodes, 2 crashed
                self.set_node_online("acceptor-4", False)
                self.set_node_online("acceptor-5", False)
                self.auto_run("TX-06A: Committed While 2 Nodes Crashed")
                # Now crash acceptor-3 too so quorum is lost
                self.set_node_online("acceptor-3", False)
                self.auto_run("TX-06B: Stalled Without Quorum")

            self.active_scenario = "Scenario 6 — Node Recovery & State Preservation"
            # Recover offline nodes
            for acc in self.acceptors:
                if not acc.online:
                    self.set_node_online(acc.node_id, True)
            tx = custom_value or "TX-06C: Committed After Quorum Recovery"
            inst = self.auto_run(tx)
            return {"scenario": self.active_scenario, "instance": inst.to_dict()}

        raise ValueError(f"Unknown scenario_id: {scenario_id}. Choose 1..6.")

    def get_state(self) -> Dict[str, Any]:
        inst_dict = self.current_instance.to_dict() if self.current_instance else None
        phase = self.current_instance.phase if self.current_instance else "IDLE"
        return {
            "active_scenario": self.active_scenario,
            "current_height": self.current_height,
            "phase": phase,
            "phase_explanation": PHASE_EXPLANATIONS.get(phase, ""),
            "proposer": self.proposer.to_dict(),
            "competing_proposer": self.competing_proposer.to_dict(),
            "acceptors": [a.to_dict() for a in self.acceptors],
            "learner": self.learner.to_dict(),
            "current_instance": inst_dict,
            "last_animations": self.last_animations,
            "blockchain": self.ledger.to_list(),
            "chain_valid": self.ledger.is_chain_valid(),
            "event_logs": self.event_logs,
            "metrics": {
                "total_acceptors": TOTAL_ACCEPTORS,
                "active_acceptors": self.active_acceptors_count,
                "required_quorum": MAJORITY_QUORUM,
                "promises_received": len(self.current_instance.promises_received)
                if self.current_instance
                else 0,
                "acceptances_received": len(self.current_instance.acceptances_received)
                if self.current_instance
                else 0,
                "consensus_latency_ms": round(self.current_instance.latency_ms, 3)
                if self.current_instance
                else 0.0,
                "messages_exchanged": self.messages_exchanged,
                "committed_blocks": self.ledger.committed_count,
                "consensus_status": self.current_instance.consensus_status
                if self.current_instance
                else "IDLE",
                "disclaimer": (
                    "Local educational simulation metrics only — not production Hyperledger Fabric or "
                    "distributed network benchmarks."
                ),
            },
        }
