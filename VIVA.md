# Viva Voce Questions & Answers (20 Questions)

### 1. What is the Paxos consensus algorithm, and who introduced it?
**Answer:** Paxos is a fault-tolerant consensus protocol introduced by **Leslie Lamport** that allows a distributed set of computers to agree on a single value even when some nodes crash or messages are delayed.

### 2. What are the three roles in Basic Paxos and how are they implemented in this project?
**Answer:**
- **Proposer (`ProposerNode` in `paxos_engine.py`):** Suggests a candidate transaction with a unique proposal number.
- **Acceptor (`AcceptorNode` in `paxos_engine.py`):** Votes on proposals, tracks `promised_proposal` and `accepted_proposal`/`accepted_value`, and enforces quorum safety.
- **Learner (`LearnerNode` in `paxos_engine.py`):** Detects when a majority of Acceptors (`>= 3`) have accepted the same `(proposal_number, value)` and triggers block commit on `EducationalBlockchain`.

### 3. Explain the four phases of Basic Paxos in your code.
**Answer:**
1. **Prepare (`start_consensus`):** Proposer broadcasts `Prepare(n)` to all 5 Acceptors.
2. **Promise (`_run_promise_phase`):** Acceptors with `n > promised_proposal` update their promise and return any prior `(accepted_proposal, accepted_value)`.
3. **Accept (`_run_accept_phase`):** After receiving `>= 3` Promises, Proposer broadcasts `Accept(n, effective_value)` where `effective_value` adopts the highest prior accepted value if one existed.
4. **Learn (`_run_learn_and_commit_phase`):** Once `>= 3` Acceptors reply `Accepted(n, v)`, the Learner finalizes the value and calls `ledger.commit_block(...)`.

### 4. Why are there 5 Acceptors and why is the quorum 3?
**Answer:** Basic Paxos requires a strict majority quorum (`floor(N / 2) + 1`). With `N = 5` Acceptors (`BTA_PEER_ORGANIZATIONS` in `bta_adapter.py`), `MAJORITY_QUORUM = 3`. Any two majorities of size 3 overlap in at least `3 + 3 - 5 = 1` Acceptor, guaranteeing that a new Proposer always sees any value chosen by a previous majority.

### 5. What happens if 1 or 2 Acceptors crash?
**Answer:** With 1 failure (`4/5` online, Scenario 2) or 2 failures (`3/5` online, Scenario 3), at least `3` Acceptors remain reachable, so both Promise and Accept quorums succeed and the block is committed.

### 6. What happens if 3 Acceptors crash (only 2 remain online)?
**Answer:** With only `2` online Acceptors (`2 < 3`), the Promise quorum fails (`consensus_status = "QUORUM_UNAVAILABLE"` in `paxos_engine.py`). Consensus halts safely and `EducationalBlockchain.commit_block()` is never called, so no block is appended (Scenario 4).

### 7. How does Paxos reject outdated proposals?
**Answer:** In `_run_promise_phase` and `_run_accept_phase`, each Acceptor checks the incoming proposal number `n` against `acc.promised_proposal`. If `n <= acc.promised_proposal` in Prepare (or `n < acc.promised_proposal` in Accept), the Acceptor rejects the message and logs `[REJECT]`.

### 8. Why must a Proposer adopt the previously accepted value returned in Promise responses?
**Answer:** If an earlier proposal achieved acceptance on a majority (or partial subset), adopting the value with the **highest** `accepted_proposal` guarantees **safety**: a newer Proposer cannot overwrite an already-chosen value with a different competing value. In `paxos_engine.py`, `_run_promise_phase` scans `inst.promises_received` for the maximum `accepted_proposal` and sets `inst.effective_value` to that value (Scenario 5).

### 9. How does your project prevent conflicting or duplicate blocks at the same height?
**Answer:** `PaxosNetwork` runs a dedicated `ConsensusInstance` per block height `h`, and `EducationalBlockchain.commit_block()` checks `if height < len(self.blocks): raise ValueError(...)` and `if len(accepted_by) < required_quorum: raise ValueError(...)`. Thus, two conflicting values or duplicate commits at the same height are impossible.

### 10. What happens during Node Recovery (Scenario 6)?
**Answer:** In `set_node_online(node_id, True)`, a crashed Acceptor comes back online **without erasing** its `promised_proposal`, `accepted_proposal`, or `accepted_value`. This preserves safety against stale ballots. Additionally, `_sync_recovered_node()` lets the recovered node learn previously chosen blocks from `LearnerNode`.

### 11. Does the faculty-provided GitHub repository (`kilroyblockchain/bta-blockchain`) implement Paxos?
**Answer:** **No.** Auditing `bta-blockchain` (commit `b3193c6f574e916d6f86801ff7748168260fd61a`) shows that `bta-network/channel-config/configtx.yaml` configures Hyperledger Fabric v2.x with `OrdererType: etcdraft` (Raft consensus), not Paxos. Therefore, our project builds an explicit educational Paxos simulator while reusing and attributing `bta-blockchain`'s 5-organization topology and response/timestamp conventions in `bta_adapter.py`.

### 12. Is your educational ledger native Hyperledger Fabric?
**Answer:** **No.** As stated in `blockchain.py`, `README.md`, and `SOURCE_MAPPING.md`, `EducationalBlockchain` is a lightweight educational SHA-256 hash-linked ledger designed specifically to visualize Paxos finality without claiming to be native Hyperledger Fabric.

### 13. What is the difference between Paxos and Raft?
**Answer:** Both are Crash Fault Tolerant (CFT) consensus protocols requiring a majority quorum (`2f + 1` nodes to tolerate `f` crashes). Raft decomposes consensus tightly around a strong elected Leader and sequential log replication, whereas Basic Paxos achieves agreement on a single value via Prepare/Promise/Accept/Learn without requiring a single permanent leader before proposing.

### 14. What is the difference between Paxos and Proof of Work (PoW)?
**Answer:** Proof of Work (used in public blockchains like Bitcoin) relies on energy-intensive cryptographic hashing puzzles and probabilistic finality in an open network. Paxos relies on message-passing quorums among known permissioned nodes, providing deterministic finality with minimal energy consumption.

### 15. Can Basic Paxos tolerate Byzantine (malicious/lying) nodes?
**Answer:** **No.** Basic Paxos only handles **crash failures** (fail-stop or dropped messages). If a malicious node lies about its promised/accepted values or sends conflicting votes to different peers, Basic Paxos safety breaks. Byzantine fault tolerance requires BFT algorithms such as PBFT.

### 16. How are blocks cryptographically linked in `blockchain.py`?
**Answer:** Each `Block` stores `previous_hash` (the SHA-256 `current_hash` of the preceding block) and computes its own `current_hash` via `compute_block_hash(index, transaction_data, timestamp, previous_hash, proposal_number)`. `EducationalBlockchain.is_chain_valid()` re-verifies every link from Genesis (`index = 0`) to the tip.

### 17. How does the dashboard communicate with the backend without hardcoded results?
**Answer:** `static/app.js` uses `fetch()` to call real REST endpoints in `server.py` (`/api/propose`, `/api/step`, `/api/auto-run`, `/api/node/toggle`, `/api/scenario`, `/api/reset`). Every state update, log entry, latency measurement (`time.perf_counter()`), and SVG packet animation is driven directly by the Python `PaxosNetwork` execution state.

### 18. How is consensus latency measured in your dashboard?
**Answer:** `PaxosNetwork.start_consensus()` records `start_perf = time.perf_counter()`, and `_run_learn_and_commit_phase()` (or failure exit) computes `(time.perf_counter() - inst.start_perf) * 1000.0` in milliseconds. The UI explicitly notes that these are local in-memory simulation timings, not production network benchmarks.

### 19. What is the "dueling proposers" livelock issue in Basic Paxos?
**Answer:** If two proposers continuously send higher `Prepare(n)` messages before either completes `Accept(n, v)`, acceptors keep updating `promised_proposal` and rejecting the other proposer's `Accept`, delaying liveness (though safety is never violated). Real systems mitigate this via a stable leader (Multi-Paxos) or randomized backoff.

### 20. Name real-world systems that use Paxos or Paxos variants.
**Answer:** As noted in the presentation (`Paxos-Consensus-Algorithm Final.pptx`), **Google Spanner** (Multi-Paxos across shards), **Google Chubby** (distributed lock service), and **Apache Cassandra** (lightweight transactions using Paxos) use Paxos in production.
