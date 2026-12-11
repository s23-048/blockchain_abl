"""Automated tests verifying Basic Paxos correctness, safety invariants, and HTTP API."""

import io
import json
import unittest

from blockchain import EducationalBlockchain
from paxos_engine import MAJORITY_QUORUM, TOTAL_ACCEPTORS, PaxosNetwork
from server import SimulatorApp, make_handler


class TestPaxosConsensus(unittest.TestCase):
    def setUp(self) -> None:
        self.net = PaxosNetwork()

    def test_01_consensus_with_five_active_acceptors(self) -> None:
        inst = self.net.auto_run("TX-5-NODES")
        self.assertEqual(inst.phase, "COMMITTED")
        self.assertEqual(inst.chosen_value, "TX-5-NODES")
        self.assertEqual(len(inst.promises_received), 5)
        self.assertEqual(len(inst.acceptances_received), 5)
        self.assertEqual(self.net.ledger.committed_count, 1)
        self.assertTrue(self.net.ledger.is_chain_valid())

    def test_02_consensus_with_four_active_acceptors(self) -> None:
        self.net.set_node_online("acceptor-5", False)
        inst = self.net.auto_run("TX-4-NODES")
        self.assertEqual(inst.phase, "COMMITTED")
        self.assertEqual(inst.chosen_value, "TX-4-NODES")
        self.assertEqual(len(inst.promises_received), 4)
        self.assertEqual(len(inst.acceptances_received), 4)
        self.assertEqual(self.net.ledger.committed_count, 1)

    def test_03_consensus_with_three_active_acceptors(self) -> None:
        self.net.set_node_online("acceptor-4", False)
        self.net.set_node_online("acceptor-5", False)
        inst = self.net.auto_run("TX-3-NODES")
        self.assertEqual(inst.phase, "COMMITTED")
        self.assertEqual(inst.chosen_value, "TX-3-NODES")
        self.assertEqual(len(inst.promises_received), MAJORITY_QUORUM)
        self.assertEqual(len(inst.acceptances_received), MAJORITY_QUORUM)
        self.assertEqual(self.net.ledger.committed_count, 1)

    def test_04_no_consensus_with_only_two_available_acceptors(self) -> None:
        self.net.set_node_online("acceptor-3", False)
        self.net.set_node_online("acceptor-4", False)
        self.net.set_node_online("acceptor-5", False)
        inst = self.net.auto_run("TX-2-NODES-FAIL")
        self.assertEqual(inst.phase, "FAILED")
        self.assertEqual(inst.consensus_status, "QUORUM_UNAVAILABLE")
        self.assertIsNone(inst.chosen_value)
        self.assertEqual(self.net.ledger.committed_count, 0)
        self.assertEqual(len(self.net.ledger.blocks), 1)  # Only genesis

    def test_05_rejection_of_outdated_proposals(self) -> None:
        # Higher proposal #5 secures promises first
        inst_high = self.net.start_consensus("TX-HIGH", explicit_proposal_number=5)
        self.net.step_next()  # PROMISE
        self.assertEqual(len(inst_high.promises_received), 5)

        # Outdated proposal #2 arrives -> must be rejected by all acceptors
        inst_old = self.net.start_consensus("TX-OUTDATED", explicit_proposal_number=2)
        self.net.step_next()  # PROMISE
        self.assertEqual(inst_old.phase, "FAILED")
        self.assertEqual(len(inst_old.promises_received), 0)
        self.assertEqual(len(inst_old.rejected_by), TOTAL_ACCEPTORS)
        self.assertEqual(self.net.ledger.committed_count, 0)

    def test_06_correct_selection_of_previously_accepted_values(self) -> None:
        # Minority accepts (#1, "VALUE-A") on acceptor-1 and acceptor-2
        self.net.inject_partial_accept(["acceptor-1", "acceptor-2"], 1, "VALUE-A")

        # Competing proposer proposes #2 with "VALUE-B" -> must adopt "VALUE-A"
        inst = self.net.start_consensus("VALUE-B", proposer_id="proposer-2", explicit_proposal_number=2)
        self.net.step_next()  # PROMISE
        self.assertEqual(inst.effective_value, "VALUE-A")
        self.assertEqual(inst.adopted_from_proposal, 1)

        self.net.step_next()  # ACCEPT
        self.net.step_next()  # LEARN & COMMIT
        self.assertEqual(inst.chosen_value, "VALUE-A")
        self.assertEqual(self.net.ledger.blocks[1].transaction_data, "VALUE-A")

    def test_07_no_conflicting_chosen_values_for_same_instance(self) -> None:
        res = self.net.run_scenario(5)
        self.assertEqual(res["instance"]["chosen_value"], "TX-05A: Approved Model Checksum")
        self.assertEqual(self.net.ledger.committed_count, 1)
        # Verify an already chosen height cannot be overwritten
        inst_height_1 = self.net.instances[1]
        self.assertEqual(inst_height_1.chosen_value, "TX-05A: Approved Model Checksum")
        with self.assertRaises(ValueError):
            self.net.ledger.commit_block(1, "CONFLICTING-TX", 99, ["acceptor-1", "acceptor-2", "acceptor-3"])

    def test_08_no_blockchain_append_without_consensus(self) -> None:
        ledger = EducationalBlockchain()
        with self.assertRaises(ValueError):
            ledger.commit_block(1, "NO-QUORUM-TX", 1, ["acceptor-1", "acceptor-2"], required_quorum=3)
        self.assertEqual(ledger.committed_count, 0)

    def test_09_no_duplicate_block_commits(self) -> None:
        ledger = EducationalBlockchain()
        ledger.commit_block(1, "FIRST-TX", 1, ["acceptor-1", "acceptor-2", "acceptor-3"])
        with self.assertRaises(ValueError):
            ledger.commit_block(1, "FIRST-TX", 2, ["acceptor-1", "acceptor-2", "acceptor-3"])
        self.assertEqual(ledger.committed_count, 1)

    def test_10_node_recovery_preserves_protocol_safety(self) -> None:
        # Commit Block #1 while acceptor-4 & acceptor-5 are offline
        self.net.set_node_online("acceptor-4", False)
        self.net.set_node_online("acceptor-5", False)
        self.net.auto_run("TX-BLOCK-1")
        self.assertEqual(self.net.ledger.committed_count, 1)
        self.assertEqual(self.net.get_acceptor("acceptor-4").learned_height, 0)

        # Advance to height #2, crash acceptor-1 after it promises & accepts #10
        self.net.set_node_online("acceptor-4", True)  # Now 4 online; learns Block #1 on recovery!
        self.assertEqual(self.net.get_acceptor("acceptor-4").learned_height, 1)
        self.assertEqual(self.net.get_acceptor("acceptor-4").learned_value, "TX-BLOCK-1")

        # Now start proposal #10 at height #2 up through ACCEPT, then crash & recover acceptor-1
        inst = self.net.start_consensus("TX-HEIGHT-2", explicit_proposal_number=10)
        self.net.step_next()  # PROMISE
        self.net.step_next()  # ACCEPT (not yet LEARN)
        self.net.set_node_online("acceptor-1", False)
        acc1_down = self.net.get_acceptor("acceptor-1")
        self.assertEqual(acc1_down.promised_proposal, 10)
        self.assertEqual(acc1_down.accepted_proposal, 10)
        self.assertEqual(acc1_down.accepted_value, "TX-HEIGHT-2")

        # Recover acceptor-1: promised & accepted state must remain intact, and stale #8 rejected
        self.net.set_node_online("acceptor-1", True)
        acc1_up = self.net.get_acceptor("acceptor-1")
        self.assertEqual(acc1_up.promised_proposal, 10)
        self.assertEqual(acc1_up.accepted_proposal, 10)
        self.assertEqual(acc1_up.accepted_value, "TX-HEIGHT-2")

        # Complete LEARN & commit height #2
        self.net.step_next()
        self.assertEqual(inst.phase, "COMMITTED")
        self.assertEqual(self.net.ledger.committed_count, 2)

    def test_11_all_six_scenarios_and_http_handler(self) -> None:
        app = SimulatorApp()
        handler_cls = make_handler(app)

        def invoke_post(path: str, payload: dict) -> dict:
            raw_body = json.dumps(payload).encode("utf-8")
            raw_req = (
                f"POST {path} HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(raw_body)}\r\n\r\n"
            ).encode("utf-8") + raw_body
            out = io.BytesIO()

            class DummySocket:
                def makefile(self, mode: str, *args, **kwargs):
                    return io.BytesIO(raw_req) if "r" in mode else out

                def sendall(self, data: bytes) -> None:
                    out.write(data)

                def close(self) -> None:
                    pass

            handler_cls(DummySocket(), ("127.0.0.1", 0), None)
            resp_text = out.getvalue().decode("utf-8")
            _, body_text = resp_text.split("\r\n\r\n", 1)
            return json.loads(body_text)

        for sid in range(1, 7):
            payload = invoke_post("/api/scenario", {"scenario_id": sid})
            self.assertEqual(payload["statusCode"], 200)
            state = payload["result"]
            if sid == 4:
                self.assertEqual(state["phase"], "FAILED")
                self.assertEqual(state["metrics"]["committed_blocks"], 0)
            else:
                self.assertEqual(state["phase"], "COMMITTED")
                self.assertGreaterEqual(state["metrics"]["committed_blocks"], 1)
                self.assertTrue(state["chain_valid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
