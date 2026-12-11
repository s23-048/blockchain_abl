# Source Mapping & Upstream Attribution

## 1. Upstream Repositories Audited

All repositories under the faculty-provided GitHub organization (`https://github.com/kilroyblockchain`) were cloned and inspected across all branches before writing implementation code:

| Repository URL | Commit ID Checked | Branches Inspected | License | Consensus Found |
| :--- | :--- | :--- | :--- | :--- |
| `https://github.com/kilroyblockchain/bta-blockchain` | `b3193c6f574e916d6f86801ff7748168260fd61a` | `master`, `dev`, `feature/BB-221`, `feature/BB-271`, `feature/BB-272`, `feature/BB-296` | Apache License 2.0 | Hyperledger Fabric `etcdraft` (Raft), **no Paxos** |
| `https://github.com/kilroyblockchain/bc-connector` | `bc3a0cd0efe895e2ad49b992b1ed9f48d0da8872` | all branches | UNLICENSED (`package.json`) | Fabric client SDK (`fabric-client`), **no Paxos** |
| `https://github.com/kilroyblockchain/bta-backend` | `7d7084d6da15670e3605be13c395c12bf1c231e9` | all branches | — | NestJS REST API, **no Paxos** |
| `https://github.com/kilroyblockchain/bta-frontend` | `700dd72ef73bf19c43d076ba2b0ba372579773c3` | all branches | — | Angular 13 UI, **no Paxos** |
| `https://github.com/kilroyblockchain/oracle-connector` | `bdffd2093b415a0aca298d50b96108dd171312ab` | all branches | — | NestJS oracle connector, **no Paxos** |
| `https://github.com/kilroyblockchain/bta-aimodel` | `master` | `master` | — | Jupyter Notebook (`MNIST_AI_MODEL.ipynb`), **no Paxos** |

### Explicit Blocker Finding
No Paxos (`Proposer`, `Acceptor`, `Learner`, `Prepare`/`Promise`/`Accept`/`Learn`) implementation exists in any repository under `https://github.com/kilroyblockchain`. `bta-blockchain` configures Hyperledger Fabric v2.x with `OrdererType: etcdraft` in `bta-network/channel-config/configtx.yaml`. Following user approval, a separate educational Paxos simulator was built and integrated with the attributed upstream blockchain components below.

---

## 2. Reused Upstream Components & Adaptations

| Original Repository & Path | Commit ID | Reused Elements | Local Target File | Modifications / Notes |
| :--- | :--- | :--- | :--- | :--- |
| `kilroyblockchain/bta-blockchain`<br>`LICENSE` | `b3193c6f574e916d6f86801ff7748168260fd61a` | Apache License 2.0 text | `LICENSE` | Preserved verbatim and appended attribution notice for derived educational extension. |
| `kilroyblockchain/bta-blockchain`<br>`bta-network/channel-config/configtx.yaml` (lines 31–204) | `b3193c6f574e916d6f86801ff7748168260fd61a` | 5 permissioned peer organizations (`PeerO1SuperAdminBtaKilroyMSP`, `PeerO2AdminBtaKilroyMSP`, `PeerO3ShBtaKilroyMSP`, `PeerO4MLOpsBtaKilroyMSP`, `PeerO5AIEngineerBtaKilroyMSP`) and host/port definitions (`7051`, `7061`, `7071`, `7081`, `7091`) | `bta_adapter.py` (`BTA_PEER_ORGANIZATIONS`) | Mapped the 5 upstream permissioned peer organizations to the 5 Paxos Acceptor identities (`acceptor-1`..`acceptor-5`) in Python so the demo requires no Docker/Fabric runtime on Apple Silicon M4. |
| `kilroyblockchain/bta-blockchain`<br>`bta-chaincode/project/project.go` (lines 62–85, 252–285) | `b3193c6f574e916d6f86801ff7748168260fd61a` | `Response` struct (`statusCode`, `message`, `result`), HTTP-style status constants (`OK=200`, `BAD_REQUEST=400`, `NOT_FOUND=404`, `CONFLICT=409`, `INTERNAL_SERVER_ERROR=500`), and `GetTxDateTimeString` (RFC3339 UTC formatting) | `bta_adapter.py` (`bta_response`, `utc_rfc3339`, `format_bta_transaction`) | Ported response envelope and RFC3339 UTC timestamp helper from Go chaincode to Python for API responses and block transaction metadata. |

---

## 3. Newly Created Educational Components

| Local File | Purpose | Notes |
| :--- | :--- | :--- |
| `paxos_engine.py` | Basic Paxos consensus simulator (`PaxosNetwork`, `AcceptorNode`, `ProposerNode`, `LearnerNode`, `ConsensusInstance`) | Implements Prepare, Promise, Accept, Learn, majority quorum (`3/5`), outdated proposal rejection, prior accepted value adoption, per-height finality, crash/recovery state preservation, and Scenarios 1–6. |
| `blockchain.py` | Educational hash-linked ledger (`EducationalBlockchain`, `Block`, `compute_block_hash`) | Explicitly **not** native Hyperledger Fabric's ledger. Enforces SHA-256 hash linking, quorum check (`>= 3`), and duplicate/conflict height rejection. |
| `server.py` | Zero-dependency Python HTTP server (`ThreadingHTTPServer`) | Serves the dashboard and REST JSON endpoints (`/api/state`, `/api/propose`, `/api/step`, `/api/auto-run`, `/api/reset`, `/api/node/toggle`, `/api/scenario`). |
| `static/index.html`, `static/styles.css`, `static/app.js` | Single-page interactive dashboard | Displays Proposer, 5 Acceptors, Learner, animated SVG message packets, 4-phase stepper, fault/recovery controls, live event logs, real metrics, and connected block cards. |
| `tests/test_paxos.py` | Automated `unittest` verification suite | Verifies all 10 required protocol invariants plus HTTP handler dispatch across all 6 scenarios. |
| `README.md`, `VIVA.md`, `SOURCE_MAPPING.md` | Academic project documentation | Prepared for viva presentation and source audit compliance. |
