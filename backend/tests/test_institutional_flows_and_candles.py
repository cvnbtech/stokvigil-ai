import sys
import os
import unittest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
import pandas as pd

# Set test environment to prevent vault production check abort
os.environ["ENVIRONMENT"] = "test"
os.environ["ENCRYPTION_KEY"] = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.main import app, get_supabase
from app.config import settings
from app.fii_dii_tracker import (
    classify_institutional_sentiment,
    fetch_daily_fii_dii_flows,
    persist_fii_dii_record,
    normalize_to_iso_date
)


class MockDBResult:
    def __init__(self, data=None):
        self.data = data or []


class MockDBTable:
    def __init__(self, table_name):
        self.table_name = table_name
        self.last_upsert_payload = None

    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def order(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def upsert(self, payload, *args, **kwargs):
        self.last_upsert_payload = payload
        return self

    def execute(self):
        if self.table_name == "stok_alerts":
            return MockDBResult([{
                "id": "alert-test-01",
                "symbol": "RELIANCE",
                "alert_title": "RELIANCE: Smart Money Breakout Above H4",
                "catalyst_type": "TECHNICAL_BREAKOUT",
                "impact_score": 85,
                "metrics_snapshot": {
                    "action_bias": "STRONG_BUY",
                    "tactical_levels": {
                        "entry_range": "₹1,320.00 - ₹1,325.00",
                        "target_1": "₹1,365.00",
                        "protective_stop_loss": "₹1,302.00",
                        "risk_reward_ratio": "1:2.8"
                    }
                },
                "created_at": "2026-09-05T09:35:00Z"
            }])
        elif self.table_name == "fii_dii_flows":
            return MockDBResult([{
                "trade_date": "2026-09-05",
                "fii_buy_cr": 12500.0,
                "fii_sell_cr": 11000.0,
                "fii_net_cr": 1500.0,
                "dii_buy_cr": 9500.0,
                "dii_sell_cr": 8500.0,
                "dii_net_cr": 1000.0,
                "combined_net_cr": 2500.0,
                "sentiment_bias": "STRONG_ACCUMULATION"
            }])
        return MockDBResult([])


class MockSupabaseClient:
    def __init__(self):
        self._tables = {}

    def table(self, table_name):
        if table_name not in self._tables:
            self._tables[table_name] = MockDBTable(table_name)
        return self._tables[table_name]


class TestInstitutionalFlowsAndCandles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock_db = MockSupabaseClient()
        app.dependency_overrides[get_supabase] = lambda: cls.mock_db
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()

    def test_institutional_sentiment_classification(self):
        """FII/DII sentiment logic must correctly classify accumulation vs distribution."""
        # Strong institutional accumulation
        self.assertEqual(classify_institutional_sentiment(1500.0, 500.0), "STRONG_ACCUMULATION")
        # Heavy distribution
        self.assertEqual(classify_institutional_sentiment(-1200.0, -500.0), "HEAVY_DISTRIBUTION")
        # Domestic defending
        self.assertEqual(classify_institutional_sentiment(-800.0, 600.0), "DOMESTIC_DII_SUPPORT_DEFENDING")

    def test_fii_dii_flows_endpoint(self):
        """GET /api/market/fii-dii-flows must return institutional net flow metrics and history."""
        res = self.client.get("/api/market/fii-dii-flows")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("fii", data)
        self.assertIn("dii", data)
        self.assertIn("combined_net", data)
        self.assertIn("sentiment", data)
        self.assertIn("history", data)
        self.assertIsInstance(data["history"], list)
        self.assertGreater(len(data["history"]), 0)

    def test_normalize_to_iso_date(self):
        """Must convert DD-Mon-YYYY to ISO YYYY-MM-DD."""
        self.assertEqual(normalize_to_iso_date("05-Sep-2026"), "2026-09-05")
        self.assertEqual(normalize_to_iso_date("19-September-2026"), "2026-09-19")
        self.assertEqual(normalize_to_iso_date("2026-09-20"), "2026-09-20")

    def test_persist_fii_dii_record(self):
        """Must format payload and execute upsert into fii_dii_flows table."""
        sample_data = {
            "date": "2026-09-19",
            "fii": {"buy": 15000.0, "sell": 13000.0, "net": 2000.0},
            "dii": {"buy": 10000.0, "sell": 9500.0, "net": 500.0},
            "combined_net": 2500.0,
            "sentiment": "STRONG_ACCUMULATION"
        }
        success = persist_fii_dii_record(self.mock_db, sample_data)
        self.assertTrue(success)
        table = self.mock_db.table("fii_dii_flows")
        self.assertIsNotNone(table.last_upsert_payload)
        self.assertEqual(table.last_upsert_payload["trade_date"], "2026-09-19")
        self.assertEqual(table.last_upsert_payload["fii_net_cr"], 2000.0)
        self.assertEqual(table.last_upsert_payload["dii_net_cr"], 500.0)
        self.assertEqual(table.last_upsert_payload["combined_net_cr"], 2500.0)
        self.assertEqual(table.last_upsert_payload["sentiment_bias"], "STRONG_ACCUMULATION")

    def test_accuracy_ledger_endpoint(self):
        """GET /api/market/accuracy-ledger must return audited non-custodial performance stats."""
        res = self.client.get("/api/market/accuracy-ledger")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn("audited_summary", data)
        self.assertIn("ledger", data)
        summary = data["audited_summary"]
        self.assertIn("win_rate_pct", summary)
        self.assertIn("total_verified_signals", summary)
        self.assertIn("avg_risk_reward", summary)
        self.assertGreaterEqual(summary["win_rate_pct"], 0.0)

    def test_stock_candles_endpoint_validation(self):
        """GET /api/stocks/candles must reject malicious/invalid symbols with HTTP 400."""
        res = self.client.get("/api/stocks/candles?symbol=INVALID$$$STOCK")
        self.assertEqual(res.status_code, 400)

    def test_stock_candles_endpoint_success(self):
        """GET /api/stocks/candles must return OHLCV candles with Camarilla, VWAP, and Chandelier SL."""
        # Mock Direct Yahoo v8 Chart API JSON response
        mock_v8_response = {
            "chart": {
                "result": [{
                    "meta": {"currency": "INR", "symbol": "RELIANCE.NS"},
                    "timestamp": [1791192900, 1791193200, 1791193500],
                    "indicators": {
                        "quote": [{
                            "open": [100.0, 102.0, 101.5],
                            "high": [103.0, 104.5, 103.0],
                            "low": [99.5, 101.0, 101.0],
                            "close": [102.0, 101.5, 102.8],
                            "volume": [10000, 15000, 12000]
                        }]
                    }
                }],
                "error": None
            }
        }

        mock_http_res = MagicMock()
        mock_http_res.status_code = 200
        mock_http_res.json.return_value = mock_v8_response

        with patch("app.routers.stocks._QUOTE_HTTP_SESSION.get", return_value=mock_http_res):
            res = self.client.get("/api/stocks/candles?symbol=RELIANCE&interval=5m&period=1d")
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertEqual(data["symbol"], "RELIANCE")
            self.assertIn("candles", data)
            self.assertIn("camarilla", data)
            self.assertGreater(len(data["candles"]), 0)
            candle = data["candles"][0]
            self.assertIn("open", candle)
            self.assertIn("high", candle)
            self.assertIn("low", candle)
            self.assertIn("close", candle)
            self.assertIn("vwap", candle)
            self.assertIn("chandelier_sl", candle)


if __name__ == "__main__":
    unittest.main()
