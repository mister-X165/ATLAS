import unittest
from unittest.mock import AsyncMock, patch

from core.claims import (
    assess_claim,
    check_evidence,
    guard_verdict,
    proposal,
    verify_claims,
    verify_relations,
)
from core.discovery import best_passage, candidate, first_party
from core.evidence import evidence, public_url
from tools.investigate import parse_request
from tools.investigate import run as investigate
from tools.verify import amount


class EvidenceTests(unittest.IsolatedAsyncioTestCase):
    def test_relevance(self):
        words = ["microsoft", "msft"]
        self.assertFalse(
            candidate("Microsoft", "https://www.microsoft.com/", words, 2025)
        )
        self.assertFalse(
            candidate(
                "Lidl report 2025", "https://lidl.com/annual-report-2025", words, 2025
            )
        )
        self.assertTrue(
            candidate(
                "Microsoft 2025 Annual Report",
                "https://microsoft.com/investor/ar2025",
                words,
                2025,
            )
        )
        self.assertFalse(
            first_party(
                "https://microsoft.com.evil.example/report", "https://microsoft.com"
            )
        )

    def test_passage_includes_financial_context(self):
        text = (
            "Apple announced its 2025 third quarter results. "
            "The Company posted quarterly revenue of $94.0 billion. "
            "1 “Today Apple is proud to report growth.”"
        )
        source = {
            "paragraphs": [
                text,
                "Apple will provide investor information on July 31, 2025.",
            ]
        }
        quote = best_passage(source, "Apple Inc.", 2025)
        self.assertIn("$94.0 billion", quote)
        self.assertIn("2025", quote)
        self.assertIn(quote, text)

    def test_exact_evidence_and_numbers(self):
        sources = [
            {
                "body": "Revenue rose to 120 million in 2025.",
                "url": "https://example.com",
            }
        ]
        self.assertIsNotNone(
            check_evidence(
                {
                    "source": 1,
                    "claim": "Revenue was 120 million in 2025.",
                    "quote": "Revenue rose to 120 million in 2025.",
                },
                sources,
            )
        )
        self.assertIsNone(
            check_evidence(
                {
                    "source": 1,
                    "claim": "Revenue was 130 million in 2025.",
                    "quote": "Revenue rose to 120 million in 2025.",
                },
                sources,
            )
        )
        self.assertIsNone(
            check_evidence(
                {
                    "source": 1,
                    "claim": "Revenue was 120 million in 2025.",
                    "quote": "Fabricated passage about 120 million.",
                },
                sources,
            )
        )
        self.assertIsNone(
            check_evidence(
                {
                    "source": 2,
                    "claim": "Revenue was 120 million in 2025.",
                    "quote": "Revenue rose to 120 million in 2025.",
                },
                sources,
            )
        )

    def test_relation_context(self):
        names = ["Apple"]
        person = ["Steve Jobs"]
        positive = "Apple Computer was founded in 1976 by Steve Jobs and Steve Wozniak."
        negative = "Steve Jobs did not found Apple Computer in 1976."
        self.assertEqual(evidence([positive], names, person, "P112"), positive)
        self.assertFalse(evidence([negative], names, person, "P112"))
        self.assertFalse(
            evidence(
                [
                    "Steve Jobs and Apple Computer were mentioned in a founder's unrelated book."
                ],
                names,
                person,
                "P112",
            )
        )
        self.assertFalse(
            evidence(
                ["Apple acquired a company owned by Steve Jobs in 1997."],
                ["Apple"],
                ["Steve Jobs"],
                "P127",
            )
        )
        self.assertFalse(
            evidence(
                ["Tim Cook replaced Steve Jobs as CEO of Apple in 2011."],
                ["Apple"],
                ["Steve Jobs"],
                "P169",
            )
        )

    def test_inputs(self):
        self.assertEqual(
            parse_request("ситуация на рынке акций компании Microsoft MSFT"),
            ("MSFT", "Microsoft", None),
        )
        self.assertEqual(amount("281.724 млрд"), 281724000000)
        self.assertEqual(proposal("junk"), [])
        self.assertEqual(
            parse_request("ситуация на рынке акций компании Apple за 2025 год"),
            ("", "Apple", 2025),
        )

    async def test_no_local_fetch(self):
        with self.assertRaises(ValueError):
            await public_url("https://127.0.0.1/test")

    async def test_url_word_quarter_does_not_change_question_period(self):
        issuer = {
            "ticker": "AAPL",
            "name": "Apple Inc.",
            "cik": "0000320193",
            "website": "https://apple.com",
            "wikidata": "Q312",
            "filings": [],
            "requested_annual": None,
            "facts": [
                {
                    "metric": "Revenue",
                    "value": 100,
                    "start": "2024-10-01",
                    "end": "2025-09-30",
                    "filed": "2025-10-30",
                    "accession": "123",
                }
            ],
        }
        with (
            patch("core.sec.lookup", AsyncMock(return_value=issuer)),
            patch("tools.quote.run", AsyncMock(return_value="price")),
            patch("tools.investigate.discover", AsyncMock(return_value=[])),
            patch("tools.investigate.query"),
        ):
            result = await investigate(
                "Apple AAPL revenue 2025 https://apple.com/news/quarter-results/"
            )
        self.assertIn("Годовые показатели", result)
        self.assertNotIn("Проверка квартальных показателей", result)

    async def test_semantic_verifier(self):
        source = [
            {"body": "Revenue was 120 million in 2025.", "url": "https://example.com"}
        ]
        extraction = '{"claims":[{"source":1,"claim":"Revenue was 120 million in 2025.","quote":"Revenue was 120 million in 2025."}]}'
        with patch(
            "core.claims.ask", AsyncMock(side_effect=[extraction, "CONTRADICTS"])
        ):
            claims = await verify_claims("revenue", source)
        self.assertEqual(claims[0]["status"], "UNKNOWN")

    def test_unrelated_predicate_is_not_a_contradiction(self):
        self.assertEqual(
            guard_verdict(
                "Steve Wozniak was CEO of Apple",
                "Steve Wozniak founded Apple.",
                "CONTRADICTS",
            ),
            "UNKNOWN",
        )
        self.assertEqual(
            guard_verdict(
                "Apple was founded by Steve Jobs",
                "Apple was not founded by Steve Jobs.",
                "CONTRADICTS",
            ),
            "CONTRADICTS",
        )
        self.assertEqual(
            guard_verdict(
                "Company A owns Company B", "Company B owns Company A.", "SUPPORTS"
            ),
            "UNKNOWN",
        )

    async def test_adjacent_sentences_and_contradiction(self):
        paragraph = (
            "Apple reported fiscal 2025 fourth quarter results. "
            "The Company posted quarterly revenue of $102.5 billion."
        )
        claim = "Apple revenue in 2025 was 102.5 billion"
        with patch("core.claims.ask", AsyncMock(side_effect=["not json", "SUPPORTS"])):
            checked = await assess_claim(claim, "https://example.com", [paragraph])
        self.assertEqual(checked["status"], "SUPPORTS")
        self.assertIn("2025", checked["quote"])
        with patch("core.claims.ask", AsyncMock(return_value='{"quote":""}')):
            self.assertIsNone(
                await assess_claim(
                    "Apple revenue in 2025 was 999 billion",
                    "https://example.com",
                    [paragraph],
                )
            )
        with patch("core.claims.ask", AsyncMock(side_effect=["not json", "SUPPORTS"])):
            checked = await assess_claim(
                "Currently Apple revenue in 2025 was 102.5 billion",
                "https://example.com",
                [paragraph],
            )
        self.assertEqual(checked["status"], "UNKNOWN")

    def test_cross_paragraph_quote_rejected(self):
        source = [
            {
                "url": "https://example.com",
                "body": "Company Alpha.\nCompany Beta.",
                "paragraphs": ["Company Alpha.", "Company Beta."],
            }
        ]
        self.assertIsNone(
            check_evidence(
                {
                    "claim": "Company Alpha and Company Beta",
                    "source": 1,
                    "quote": "Company Alpha.\nCompany Beta.",
                },
                source,
            )
        )

    async def test_relation_direction_to_model(self):
        edge = {
            "property": "P1830",
            "source_name": "Company A",
            "target_name": "Company B",
            "evidence": "Company A owns Company B.",
        }
        model = AsyncMock(return_value='{"verdicts":[{"id":0,"verdict":"SUPPORTS"}]}')
        with patch("core.claims.ask", model):
            result = await verify_relations([edge])
        self.assertEqual(result[0], "SUPPORTS")
        self.assertIn("Company A owns Company B", model.await_args.args[0])
