import json
import threading
import unittest
import urllib.error
import urllib.request

from qatra.data import create_seed_store
from qatra.web import make_server


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(port=0, store=create_seed_store())
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as res:
            return res.status, res.read().decode("utf-8")

    def get_json(self, path):
        status, body = self.get(path)
        return status, json.loads(body)

    def post_json(self, path, payload):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as res:
                return res.status, json.loads(res.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_dashboard_is_arabic_rtl(self):
        status, html = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn('dir="rtl"', html)
        self.assertIn("قطرة", html)
        self.assertIn("مخزون الدم حسب الفصيلة", html)

    def test_stats_endpoint(self):
        status, stats = self.get_json("/api/stats")
        self.assertEqual(status, 200)
        # >= 20: other tests share this server and may add a donor first.
        self.assertGreaterEqual(stats["total_donors"], 20)
        self.assertIn("O-", stats["critical_types"])

    def test_inventory_has_all_eight_types(self):
        status, data = self.get_json("/api/inventory")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["inventory"]), 8)

    def test_compatibility_endpoint(self):
        status, data = self.get_json("/api/compatibility")
        self.assertEqual(status, 200)
        self.assertTrue(all(data["matrix"]["O-"].values()))
        self.assertEqual(data["matrix"]["AB+"]["O+"], False)

    def test_add_donor_then_it_appears_in_list(self):
        status, data = self.post_json("/api/donors", {
            "name": "متبرع جديد", "blood_type": "O-", "governorate": "القاهرة",
            "age": 30, "weight_kg": 80, "hemoglobin": 14.5})
        self.assertEqual(status, 201)
        self.assertTrue(data["donor"]["eligible"])
        _, listing = self.get_json("/api/donors")
        names = [d["name"] for d in listing["donors"]]
        self.assertIn("متبرع جديد", names)

    def test_add_donor_with_bad_type_is_rejected(self):
        status, data = self.post_json("/api/donors", {
            "name": "خطأ", "blood_type": "X+", "governorate": "القاهرة",
            "age": 30, "weight_kg": 80})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_create_request_matches_and_allocate(self):
        status, data = self.post_json("/api/requests", {
            "hospital": "القصر العيني", "governorate": "القاهرة",
            "blood_type": "A+", "units_needed": 1, "urgency": "عاجل",
            "patient_name": "حالة اختبار"})
        self.assertEqual(status, 201)
        request_id = data["request"]["id"]

        status, matches = self.get_json(f"/api/requests/{request_id}/matches")
        self.assertEqual(status, 200)
        self.assertGreater(len(matches["matches"]), 0)
        for donor in matches["matches"]:
            self.assertTrue(donor["eligible"])

        status, allocated = self.post_json(
            f"/api/requests/{request_id}/allocate", {})
        self.assertEqual(status, 200)
        self.assertEqual(len(allocated["allocated"]), 1)
        self.assertEqual(allocated["request"]["status"], "fulfilled")

    def test_record_donation_adds_unit(self):
        _, before = self.get_json("/api/stats")
        _, donors = self.get_json("/api/donors")
        eligible = next(d for d in donors["donors"] if d["eligible"])
        status, data = self.post_json("/api/donations",
                                      {"donor_id": eligible["id"]})
        self.assertEqual(status, 201)
        self.assertIn("expiry_date", data["unit"])
        _, after = self.get_json("/api/stats")
        self.assertEqual(after["available_units"],
                         before["available_units"] + 1)

    def test_unknown_path_is_404(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.get("/api/nope")
        self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
