"""Unit and integration tests for JEV-PAC.

Run from the repository root:

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jevpac.catalogue import CatalogueAdapter
from jevpac.controller import CommitController, CommitPolicy
from jevpac.parser import ParseResult, parse, set_brands, set_colours
from jevpac.scoring import HybridScorer, ScoringContext


def _rows():
    import csv
    with open(ROOT / "catalogue.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


ROWS = _rows()
DOMAIN = CatalogueAdapter(ROWS)
set_brands(sorted({r["brand"] for r in ROWS if r.get("brand")}))
set_colours(sorted({r["colour"] for r in ROWS if r.get("colour")}))


class ParserTests(unittest.TestCase):
    def test_basic_constraints(self):
        p = parse("black running shoes from Pacevo under 2000 size 9")
        self.assertEqual(p.filters["category"], "running shoes")
        self.assertEqual(p.filters["colour"], "black")
        self.assertEqual(p.filters["brand"].lower(), "pacevo")
        self.assertEqual(p.filters["max_price"], 2000)
        self.assertEqual(p.filters["size"], "9")

    def test_last_mention_wins(self):
        p = parse("black running shoes, no wait, white")
        self.assertEqual(p.filters["colour"], "white")
        p = parse("size M, oops, XS kurta")
        self.assertEqual(p.filters["size"], "XS")
        p = parse("by Pacevo, actually make it Kudova")
        self.assertEqual(p.filters["brand"].lower(), "kudova")

    def test_hinglish_numbers(self):
        self.assertEqual(parse("slides pandrah sau se kam").filters["max_price"], 1500)
        self.assertEqual(parse("jacket saadhe teen hazaar tak").filters["max_price"], 3500)
        self.assertEqual(parse("watch dhai hazaar ke andar").filters["max_price"], 2500)
        self.assertEqual(parse("shoes under 0.8k").filters["max_price"], 800)
        self.assertEqual(parse("shoes under 7,500").filters["max_price"], 7500)

    def test_price_phrases(self):
        for text, value in [
            ("shirt less than 900", 900),
            ("shirt not more than 1,200", 1200),
            ("shirt up to 1100", 1100),
            ("shirt 1700 se kam", 1700),
            ("shirt 2500 tak", 2500),
            ("shirt 1700 ke andar", 1700),
            ("shirt budget 2k", 2000),
        ]:
            self.assertEqual(parse(text).filters.get("max_price"), value, text)

    def test_size_not_read_from_price(self):
        p = parse("shoes under 2000 size 9")
        self.assertEqual(p.filters["size"], "9")
        p = parse("shoes under 2000")
        self.assertNotIn("size", p.filters)

    def test_single_letter_sizes_need_a_cue(self):
        self.assertNotIn("size", parse("i want a shirt").filters)
        self.assertEqual(parse("shirt size m").filters["size"], "M")
        self.assertEqual(parse("shirt in size l").filters["size"], "L")

    def test_numeric_size_ranges(self):
        self.assertEqual(parse("jeans waist 32").filters["size"], "32")
        self.assertEqual(parse("running shoes size 11").filters["size"], "11")

    def test_revision_and_dangling_signals(self):
        self.assertTrue(parse("black shoes, no wait").revision_cue)
        self.assertTrue(parse("shoes under").dangling)
        self.assertTrue(parse("shoes under").price_incomplete)
        # A bare digit is a complete price; only a trailing number *word* can
        # still be extended ("one thousand five" -> "... five hundred").
        self.assertFalse(parse("shoes under 700").price_incomplete)
        self.assertTrue(parse("shoes under seven hundred").price_incomplete)

    def test_trailing_digit_price_is_complete(self):
        self.assertFalse(parse("shoes under 700 rupees").price_incomplete)
        self.assertFalse(parse("shoes under 2000.").price_incomplete)

    def test_category_synonyms(self):
        self.assertEqual(parse("chappals").filters["category"], "sandals")
        self.assertEqual(parse("flip flops").filters["category"], "sandals")
        self.assertEqual(parse("t shirt").filters["category"], "t-shirts")
        self.assertEqual(parse("joggers").filters["category"], "track pants")
        self.assertEqual(parse("rucksack").filters["category"], "backpacks")


class CatalogueTests(unittest.TestCase):
    def test_filter_and_uniqueness(self):
        rows = DOMAIN.filter({"category": "sandals", "colour": "olive",
                              "size": "6", "brand": "Urbanyx", "max_price": 700})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["product_id"], "P0171")

    def test_filter_is_case_insensitive(self):
        a = DOMAIN.filter({"category": "SANDALS"})
        b = DOMAIN.filter({"category": "sandals"})
        self.assertEqual([r["product_id"] for r in a], [r["product_id"] for r in b])

    def test_canonical_signature_is_order_independent(self):
        s1 = DOMAIN.canonical_signature({"category": "caps", "colour": "red"})
        s2 = DOMAIN.canonical_signature({"colour": "RED", "category": "caps"})
        self.assertEqual(s1, s2)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.policy = CommitPolicy(lag_price=0, lag_other=0, cooldown=2,
                                   max_commits=1, tau_commit=0.0, tau_margin=0.0,
                                   verify_with_search=False)
        self.ctrl = CommitController(DOMAIN, self.policy)

    def _step(self, t, text):
        parsed = parse(text)
        candidates = DOMAIN.filter(parsed.effective_filters)
        return self.ctrl.step(t=t, parse_result=parsed, candidates=candidates), candidates

    def test_commits_on_singleton(self):
        out, cands = self._step(1, "olive Urbanyx size 6 UK slides under 700")
        self.assertEqual(len(cands), 1)
        self.assertIsNotNone(out)
        self.assertEqual(out["commit"], cands[0]["product_id"])

    def test_waits_when_ambiguous(self):
        out, cands = self._step(1, "sandals")
        self.assertGreater(len(cands), 1)
        self.assertIsNone(out)

    def test_price_lag(self):
        ctrl = CommitController(DOMAIN, CommitPolicy(
            lag_price=1, lag_other=0, cooldown=2, tau_commit=0.0, tau_margin=0.0,
            verify_with_search=False))
        text = "olive Urbanyx size 6 UK slides under 700"
        parsed = parse(text)
        cands = DOMAIN.filter(parsed.effective_filters)
        self.assertEqual(len(cands), 1)
        # The singleton appears, but a price-bearing request waits one word.
        self.assertIsNone(ctrl.step(t=1, parse_result=parsed, candidates=cands))
        self.assertIsNotNone(ctrl.step(t=2, parse_result=parsed, candidates=cands))

    def test_only_one_commit(self):
        out, cands = self._step(1, "olive Urbanyx size 6 UK slides under 700")
        self.assertIsNotNone(out)
        again, _ = self._step(2, "olive Urbanyx size 6 UK slides under 700")
        self.assertIsNone(again)

    def test_post_commit_invalidation(self):
        out, cands = self._step(1, "olive Urbanyx size 6 UK slides under 700")
        pid = out["commit"]
        # A correction removes the committed product from the candidate set.
        later, _ = self._step(2, "olive Urbanyx size 6 UK slides under 700, actually black")
        self.assertIsNone(later)
        rec = self.ctrl.ledger.last
        self.assertEqual(rec.product_id, pid)
        self.assertEqual(rec.status, "INVALIDATED")

    def test_resolve_prefers_singleton(self):
        parsed = parse("olive Urbanyx size 6 UK slides under 700")
        cands = DOMAIN.filter(parsed.filters)
        self.assertEqual(self.ctrl.resolve(cands, parsed, []), cands[0]["product_id"])


class ScoringTests(unittest.TestCase):
    def test_option_sets_have_required_heads(self):
        parsed = parse("sandals under 2000")
        cands = DOMAIN.filter(parsed.filters)
        ctx = ScoringContext(prefix="sandals under 2000", active_constraints=parsed.filters,
                             candidates=cands, domain=DOMAIN,
                             query_tokens=["sandals", "under", "2000"])
        scored = HybridScorer(DOMAIN).build_and_score(ctx, top_k=5)
        for head in ("next_word", "next_attribute", "next_value", "target_product"):
            self.assertIn(head, scored["option_sets"])
            self.assertIn(head, scored["scores"])
        self.assertFalse(scored["jev_available"])

    def test_target_distribution_normalised(self):
        parsed = parse("sandals under 2000")
        cands = DOMAIN.filter(parsed.filters)
        ctx = ScoringContext(prefix="sandals under 2000", active_constraints=parsed.filters,
                             candidates=cands, domain=DOMAIN,
                             query_tokens=["sandals", "under", "2000"])
        scored = HybridScorer(DOMAIN).build_and_score(ctx, top_k=5)
        total = sum(r["confidence"] for r in scored["scores"]["target_product"])
        self.assertAlmostEqual(total, 1.0, places=5)


class StateTests(unittest.TestCase):
    def test_constraint_state_tracking(self):
        from jevpac.state import ConstraintState
        state = ConstraintState()
        state.reset("req_test")
        self.assertEqual(state.request_id, "req_test")

        p1 = parse("black running shoes")
        state.update("shoes", p1)
        self.assertEqual(state.active_constraints.get("colour"), "black")
        self.assertEqual(state.active_constraints.get("category"), "running shoes")
        self.assertEqual(len(state.superseded_constraints), 0)

        p2 = parse("black running shoes, no wait, white")
        state.update("white", p2)
        self.assertEqual(state.active_constraints.get("colour"), "white")
        self.assertEqual(len(state.superseded_constraints), 1)
        self.assertEqual(state.superseded_constraints[0]["attribute"], "colour")
        self.assertEqual(state.superseded_constraints[0]["value"], "black")
        self.assertIn(state.superseded_constraints[0]["reason"], ("revision", "correction"))

    def test_hinglish_revision_cues(self):
        p1 = parse("kala shoes ruko safed")
        self.assertEqual(p1.filters.get("colour"), "white")
        self.assertTrue(p1.revision_cue or "white" in p1.filters.values())
        p2 = parse("shoes under 2000 nahi under 1500")
        self.assertEqual(p2.filters.get("max_price"), 1500)


class AgentIntegrationTests(unittest.TestCase):
    def test_dev_subset_is_exact(self):
        from evaluate import Tools, score_one
        from jevpac.agent import Agent

        with open(ROOT / "dev.jsonl", encoding="utf-8") as fh:
            requests = [json.loads(line) for line in fh][:10]
        tools = Tools()
        agent = Agent(tools)
        for req in requests:
            tools.searches = 0
            agent.start(req["id"])
            commits, current = [], None
            for t, word in enumerate(req["words"], 1):
                out = agent.observe(word)
                if out and out.get("commit") and out["commit"] != current:
                    current = out["commit"]
                    commits.append((t, current))
            final = agent.finish() or current
            self.assertEqual(final, req["target"], req["id"])
            self.assertEqual(score_one(req, commits, final, tools.searches, None)["wrong_commits"], 0)

    def test_finish_is_safe_without_words(self):
        from evaluate import Tools
        from jevpac.agent import Agent

        agent = Agent(Tools())
        agent.start("empty")
        self.assertIn(agent.finish(), {None} | set(DOMAIN.by_id))


if __name__ == "__main__":
    unittest.main()
