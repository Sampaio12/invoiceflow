import sys, os, io, json, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from invoiceflow.cli import main
from invoiceflow.storage import JsonStore, StoreError, empty_store

class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(); self.db = os.path.join(self.dir, "cli.json")
    def run_cli(self, *argv):
        out = io.StringIO(); code = main(["--db", self.db, *argv], out=out)
        return code, out.getvalue()
    def test_full_flow(self):
        code, out = self.run_cli("client", "add", "Ana", "--email", "ana@x.example")
        self.assertEqual(code, 0); self.assertIn("CLI-0001", out)
        code, out = self.run_cli("invoice", "create", "CLI-0001", "--issue-date", "2026-12-01")
        self.assertEqual(code, 0)
        code, out = self.run_cli("invoice", "add-item", "INV-2026-0001", "Design", "--qty", "2", "--price", "300.00")
        self.assertEqual(code, 0); self.assertIn("600.00", out)
        code, _ = self.run_cli("invoice", "send", "INV-2026-0001"); self.assertEqual(code, 0)
        code, out = self.run_cli("invoice", "pay", "INV-2026-0001", "600.00")
        self.assertEqual(code, 0); self.assertIn("paid", out)
        code, out = self.run_cli("report", "summary"); self.assertEqual(code, 0)
        self.assertIn("collected", out)
    def test_business_error_exit_1(self):
        code, _ = self.run_cli("client", "show", "CLI-9999"); self.assertEqual(code, 1)
    def test_usage_error_exit_2(self):
        with self.assertRaises(SystemExit) as cm: main(["--db", self.db, "bogus"])
        self.assertEqual(cm.exception.code, 2)
    def test_demo_runs(self):
        out = io.StringIO(); code = main(["demo"], out=out)
        self.assertEqual(code, 0); self.assertIn("Invoice INV-", out.getvalue())
        self.assertIn("Summary:", out.getvalue())
    def test_export_ledger(self):
        self.run_cli("client", "add", "Ana")
        self.run_cli("invoice", "create", "CLI-0001")
        target = os.path.join(self.dir, "ledger.csv")
        code, _ = self.run_cli("export", "ledger", "--out", target); self.assertEqual(code, 0)
        with open(target) as fh: self.assertIn("number,client", fh.read())
    def test_version(self):
        with self.assertRaises(SystemExit) as cm: main(["--version"])
        self.assertEqual(cm.exception.code, 0)

class StorageTests(unittest.TestCase):
    def setUp(self): self.dir = tempfile.mkdtemp(); self.path = os.path.join(self.dir, "s.json")
    def test_missing_file_gives_empty(self):
        self.assertEqual(JsonStore(self.path).load()["clients"], [])
    def test_save_load_roundtrip_and_backup(self):
        store = JsonStore(self.path); data = empty_store(); store.save(data)
        data["clients"].append({"id": "CLI-0001"}); store.save(data)
        self.assertTrue(os.path.exists(self.path + ".bak"))
        self.assertEqual(JsonStore(self.path).load()["clients"][0]["id"], "CLI-0001")
    def test_corrupt_file_raises_not_overwrites(self):
        with open(self.path, "w") as fh: fh.write("{not json")
        with self.assertRaises(StoreError): JsonStore(self.path).load()
        with open(self.path) as fh: self.assertEqual(fh.read(), "{not json")
    def test_wrong_schema_raises(self):
        with open(self.path, "w") as fh: json.dump({"schema_version": 99}, fh)
        with self.assertRaises(StoreError): JsonStore(self.path).load()
    def test_missing_keys_raise(self):
        with open(self.path, "w") as fh: json.dump({"schema_version": 1}, fh)
        with self.assertRaises(StoreError): JsonStore(self.path).load()

if __name__ == "__main__": unittest.main()
