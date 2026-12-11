# Paxos Consensus Algorithm — Interactive Permissioned Blockchain Demonstration

## 1. Abstract
Distributed ledger systems require multiple independent nodes to agree on the exact sequence of committed transactions even when some machines crash or messages are delayed. This academic microproject demonstrates **Leslie Lamport's Basic Paxos consensus algorithm** inside a permissioned 5-node blockchain context. Built using a lightweight Python standard-library backend and an interactive single-page web dashboard, the simulator visualizes the four Paxos phases (**Prepare**, **Promise**, **Accept**, **Learn**), enforces majority quorum (`3` of `5` acceptors), models crash faults and state-preserving node recovery, prevents conflicting or duplicate block commits at the same height, and records real execution logs and metrics.

## 2. Problem Statement
In a permissioned multi-organization network, nodes can unexpectedly go offline (crash failures) or multiple proposers can issue competing proposals simultaneously. Without a formally safe consensus protocol, different nodes could record conflicting transactions at the same block height, breaking ledger consistency. The problem is to clearly demonstrate how Basic Paxos achieves **safety** (never choosing two conflicting values for the same block height) and **crash fault tolerance** (making progress whenever a majority quorum of nodes is available) before appending any block to the ledger.

## 3. Objectives
- Demonstrate the three core Paxos roles: **Proposer**, **Acceptor**, and **Learner**.
- Visually animate and explain all four phases: **Prepare**, **Promise**, **Accept**, and **Learn**.
- Enforce a fixed membership of **5 Acceptors** with a **majority quorum of 3** (`floor(5/2) + 1 = 3`).
- Prove **consensus finality** and **blockchain ledger consistency** by committing blocks only after majority agreement and rejecting conflicting/duplicate commits at the same height.
- Demonstrate all six classroom scenarios: normal consensus, 1-node failure, 2-node failures, majority unavailability (3 nodes down), competing proposals, and node recovery with preserved state.
- Reuse and attribute permissioned consortium identities and payload conventions from `kilroyblockchain/bta-blockchain` without falsely claiming that the educational ledger is native Hyperledger Fabric.

## 4. Paxos Architecture
Following the project presentation (`Paxos-Consensus-Algorithm Final.pptx`), the network consists of:
- **Primary Proposer (`proposer-1`)** (plus `proposer-2` during competing-proposal demonstrations): Suggests a candidate transaction/block value paired with a unique, monotonically increasing proposal number `n`.
- **5 Acceptors (`acceptor-1` to `acceptor-5`)**: Represent the 5 permissioned organizations from `bta-blockchain`'s `configtx.yaml`. Each Acceptor stores durable voting state:
  - `promised_proposal`: Highest proposal number `n` it has promised not to undercut.
  - `accepted_proposal` and `accepted_value`: The highest-numbered proposal and value it has accepted so far.
- **Primary Learner (`learner-1`)**: Observes `Accepted` messages from Acceptors; once a majority (`>= 3`) accepts the same `(n, v)`, the Learner declares consensus finality and triggers block commit on the educational ledger.

## 5. Algorithm Pseudocode

```text
// Per-Block-Height Basic Paxos Instance (N = 5 Acceptors, Quorum Q = 3)

// Phase 1: Prepare (Proposer)
choose unique proposal number n > previous proposals
broadcast Prepare(n) to all Acceptors

// Phase 2: Promise (Acceptor)
on receive Prepare(n):
    if n > promised_proposal:
        promised_proposal := n
        reply Promise(n, accepted_proposal, accepted_value)
    else:
        reply Reject(n, promised_proposal)

// Phase 3: Accept (Proposer -> Acceptor)
wait for Promise responses from at least Q = 3 Acceptors
if any Promise contains accepted_value != null:
    v := accepted_value with the highest accepted_proposal
else:
    v := proposer's own candidate value
broadcast Accept(n, v) to all Acceptors

on receive Accept(n, v):
    if n >= promised_proposal:
        promised_proposal := n
        accepted_proposal := n
        accepted_value := v
        reply Accepted(n, v) to Learner
    else:
        reply Reject(n, promised_proposal)

// Phase 4: Learn & Ledger Commit (Learner)
if at least Q = 3 Acceptors reply Accepted(n, v) for height h:
    mark height h as chosen with value v (immutable finality)
    append Block(h, v, prev_hash, sha256_hash) to EducationalBlockchain
```

## 6. Explanation of the Four Phases
1. **Phase 1 — Prepare:** The Proposer assigns a unique proposal number `#n` and broadcasts `Prepare(n)` to all 5 Acceptors, asking them to block any older proposals with numbers `< n`.
2. **Phase 2 — Promise:** Each online Acceptor checks if `n > promised_proposal`. If yes, it updates `promised_proposal = n` and returns `Promise(n)` along with any `(accepted_proposal, accepted_value)` it previously accepted. If `n <= promised_proposal`, it rejects the outdated proposal. At least 3 Promises are required to proceed.
3. **Phase 3 — Accept:** Once 3 Promises arrive, the Proposer selects the value associated with the highest `accepted_proposal` returned in those Promises (or its own value if none was returned) and broadcasts `Accept(n, v)`. Online Acceptors accept `(n, v)` only if `n >= promised_proposal`.
4. **Phase 4 — Learn:** When 3 or more Acceptors report `Accepted(n, v)`, the Learner recognizes that value `v` has been chosen for block height `h`, commits the SHA-256 hash-linked block to the educational blockchain, and shares the decision with online nodes.

## 7. System Architecture Diagram

```mermaid
flowchart LR
    UI["Web Dashboard (HTML/CSS/JS)"] <-->|"HTTP JSON API"| API["server.py (ThreadingHTTPServer)"]
    API --> Engine["paxos_engine.py (Proposer, 5 Acceptors, Learner)"]
    Engine --> Adapter["bta_adapter.py (BTA 5-Org MSP & Response Schema)"]
    Engine -->|"Commit only on Quorum >= 3"| Ledger["blockchain.py (Educational SHA-256 Ledger)"]
```

## 8. Original GitHub Source Attribution
- **Faculty Reference Organization:** `https://github.com/kilroyblockchain`
- **Inspected Repository:** `https://github.com/kilroyblockchain/bta-blockchain` (commit `b3193c6f574e916d6f86801ff7748168260fd61a`, Apache License 2.0)
- **Audit Result:** Upstream `bta-blockchain` uses Hyperledger Fabric v2.x with **`OrdererType: etcdraft`** (`bta-network/channel-config/configtx.yaml`), not Paxos. No Paxos code exists in `kilroyblockchain` repositories.
- **Reused Upstream Elements:** The 5 permissioned peer organizations from `bta-network/channel-config/configtx.yaml` and the `Response` / status code / RFC3339 UTC timestamp conventions from `bta-chaincode/project/project.go` are reused via `bta_adapter.py` and documented in `SOURCE_MAPPING.md`.
- **Clear Separation:** The consensus engine (`paxos_engine.py`) and hash-linked ledger (`blockchain.py`) are an **educational simulator** and are **not** claimed to be native Hyperledger Fabric.

## 9. Installation Instructions
Compatible natively with **macOS on Apple Silicon (M4 / arm64)** using only Python 3 standard library (`Python 3.9+`, verified on `Python 3.14.1`). No external pip packages, Node modules, Docker containers, or cloud services are required.

```bash
cd "/Users/sharanabasava/7th sem/blc"
python3 --version
```

## 10. Execution Commands
Run the automated test suite:
```bash
python3 -m unittest discover -s tests -v
```

Start the interactive dashboard server:
```bash
python3 server.py
```
Then open `http://127.0.0.1:8080` in your browser. (Optionally specify another port via `PORT=8081 python3 server.py`.)

## 11. Demonstration Scenarios
1. **Scenario 1 — Normal Consensus:** All 5 acceptors online; submits a transaction, completes Prepare → Promise → Accept → Learn, and commits Block #1.
2. **Scenario 2 — Single Node Failure:** `acceptor-5` crashes (`4/5` online); majority quorum `3` still succeeds and commits a block.
3. **Scenario 3 — Two Node Failures:** `acceptor-4` and `acceptor-5` crash (`3/5` online); exact minimum quorum `3` succeeds and commits a block.
4. **Scenario 4 — Majority Unavailable:** `acceptor-3`, `acceptor-4`, `acceptor-5` crash (`2/5` online); quorum fails (`2 < 3`), consensus stalls safely, and **no block is appended**.
5. **Scenario 5 — Conflicting Proposals:** `proposer-1` gets minority acceptance (`#1`, `"TX-05A: Approved Model Checksum"`) on 2 nodes; `proposer-2` issues competing `#2` with a conflicting candidate; acceptors reject stale `#1`, and `proposer-2` adopts `"TX-05A"` via the highest-accepted rule, proving two conflicting values cannot be chosen.
6. **Scenario 6 — Node Recovery:** Offline acceptors recover with preserved `promised_proposal` / `accepted_proposal` state, restore quorum `>= 3`, sync missed chosen blocks from the Learner, and commit new blocks.

## 12. Results
- Automated verification (`tests/test_paxos.py`) passes all 11 test cases covering 5/4/3/2 active nodes, stale ballot rejection, prior accepted value adoption, conflict prevention, no append without quorum, no duplicate commits, and crash-recovery safety.
- Local simulation latency per round on Apple Silicon M4 is typically sub-millisecond (`< 1 ms`) because messages execute in-process over memory; **these local simulation metrics are for educational visualization only and are not production distributed-network benchmarks**.

## 13. Advantages
- **Strong Safety Guarantee:** Never commits two conflicting values at the same block height.
- **Crash Fault Tolerance:** Continues operating with up to `f = 2` node crashes out of `2f + 1 = 5` nodes.
- **Energy Efficient:** Eliminates Proof-of-Work mining puzzles, suitable for permissioned consortium networks.
- **Deterministic Finality:** Once learned by a majority, a chosen block is final and cannot fork.

## 14. Limitations
- **Crash Fault Tolerant Only (Not Byzantine Fault Tolerant):** **Basic Paxos handles crash failures (nodes stopping or dropping messages) and is NOT inherently Byzantine fault tolerant.** It assumes nodes do not lie, forge signatures, or send conflicting malicious messages (for Byzantine faults, BFT protocols such as PBFT or HotStuff are required).
- **Liveness Under Contention (Dueling Proposers):** Two competing proposers repeatedly outbidding each other with higher proposal numbers can delay progress without leader election / randomized backoff.
- **Quorum Requirement:** Cannot make progress when fewer than a majority (`< 3` of `5`) acceptors are reachable.

## 15. Conclusion
This project demonstrates how Basic Paxos bridges unreliable distributed machines and consistent permissioned blockchain ledgers. By enforcing a majority quorum (`3/5`), strict proposal ordering, and adoption of prior accepted values, Paxos guarantees ledger consistency and finality across crash failures and competing proposals without energy-intensive mining.
