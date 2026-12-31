import unittest
from datetime import date, timedelta

from qatra.core import (
    BLOOD_TYPES, Store, can_donate_to, compatible_donor_types,
    compatibility_matrix, inventory_level,
)
from qatra.data import create_seed_store

TODAY = date(2026, 12, 31)


def make_donor(store, **overrides):
    fields = dict(name="متبرع اختبار", blood_type="O+", governorate="القاهرة",
                  age=30, weight_kg=75, hemoglobin=14.0,
                  last_donation_date=TODAY - timedelta(days=200),
                  donations_count=3)
    fields.update(overrides)
    return store.add_donor(**fields)


class CompatibilityTests(unittest.TestCase):
    def test_universal_donor_o_negative_gives_to_all(self):
        for recipient in BLOOD_TYPES:
            self.assertTrue(can_donate_to("O-", recipient), recipient)

    def test_universal_recipient_ab_positive_receives_from_all(self):
        for donor in BLOOD_TYPES:
            self.assertTrue(can_donate_to(donor, "AB+"), donor)

    def test_o_positive_recipient_only_o_types(self):
        self.assertEqual(set(compatible_donor_types("O+")), {"O-", "O+"})

    def test_o_negative_recipient_only_o_negative(self):
        self.assertEqual(compatible_donor_types("O-"), ["O-"])

    def test_a_positive_donor_recipients(self):
        self.assertTrue(can_donate_to("A+", "A+"))
        self.assertTrue(can_donate_to("A+", "AB+"))
        self.assertFalse(can_donate_to("A+", "A-"))
        self.assertFalse(can_donate_to("A+", "O+"))
        self.assertFalse(can_donate_to("A+", "B+"))

    def test_rh_negative_donor_can_give_to_positive_not_reverse(self):
        self.assertTrue(can_donate_to("B-", "B+"))
        self.assertFalse(can_donate_to("B+", "B-"))

    def test_ab_negative_donor_only_ab(self):
        self.assertTrue(can_donate_to("AB-", "AB-"))
        self.assertTrue(can_donate_to("AB-", "AB+"))
        self.assertFalse(can_donate_to("AB-", "A+"))

    def test_matrix_is_complete_and_consistent(self):
        matrix = compatibility_matrix()
        self.assertEqual(set(matrix), set(BLOOD_TYPES))
        for donor in BLOOD_TYPES:
            self.assertEqual(set(matrix[donor]), set(BLOOD_TYPES))
            for recipient in BLOOD_TYPES:
                self.assertEqual(matrix[donor][recipient],
                                 can_donate_to(donor, recipient))

    def test_unknown_type_raises(self):
        with self.assertRaises(ValueError):
            can_donate_to("X+", "O+")
        with self.assertRaises(ValueError):
            compatible_donor_types("")


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()

    def test_healthy_donor_is_eligible(self):
        self.assertTrue(make_donor(self.store).is_eligible(TODAY))

    def test_age_boundaries(self):
        self.assertTrue(make_donor(self.store, age=18).is_eligible(TODAY))
        self.assertTrue(make_donor(self.store, age=65).is_eligible(TODAY))
        self.assertFalse(make_donor(self.store, age=17).is_eligible(TODAY))
        self.assertFalse(make_donor(self.store, age=66).is_eligible(TODAY))

    def test_weight_boundary(self):
        self.assertTrue(make_donor(self.store, weight_kg=50).is_eligible(TODAY))
        self.assertFalse(make_donor(self.store, weight_kg=49.9).is_eligible(TODAY))

    def test_hemoglobin_boundary(self):
        self.assertTrue(make_donor(self.store, hemoglobin=12.5).is_eligible(TODAY))
        self.assertFalse(make_donor(self.store, hemoglobin=12.4).is_eligible(TODAY))

    def test_ninety_day_gap_boundary(self):
        exactly = make_donor(
            self.store, last_donation_date=TODAY - timedelta(days=90))
        too_soon = make_donor(
            self.store, last_donation_date=TODAY - timedelta(days=89))
        self.assertTrue(exactly.is_eligible(TODAY))
        eligible, reasons = too_soon.eligibility(TODAY)
        self.assertFalse(eligible)
        self.assertTrue(any("باقي 1 يوم" in r for r in reasons))

    def test_first_time_donor_is_eligible(self):
        donor = make_donor(self.store, last_donation_date=None, donations_count=0)
        self.assertTrue(donor.is_eligible(TODAY))

    def test_multiple_reasons_are_all_reported(self):
        donor = make_donor(self.store, age=17, weight_kg=45, hemoglobin=11.0)
        eligible, reasons = donor.eligibility(TODAY)
        self.assertFalse(eligible)
        self.assertEqual(len(reasons), 3)


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.request = self.store.create_request(
            "القصر العيني", "القاهرة", "A+", 2, urgency="حرج")

    def test_only_compatible_and_eligible_donors_match(self):
        good = make_donor(self.store, name="مناسب", blood_type="A+")
        make_donor(self.store, name="غير متوافق", blood_type="B+")
        make_donor(self.store, name="غير مؤهل", blood_type="O-",
                   last_donation_date=TODAY - timedelta(days=10))
        matches = self.store.find_matching_donors(self.request, TODAY)
        self.assertEqual([d.id for d in matches], [good.id])

    def test_same_governorate_first_then_exact_type_then_o_negative_last(self):
        far_exact = make_donor(self.store, name="بعيد نفس الفصيلة",
                               blood_type="A+", governorate="أسيوط")
        near_compatible = make_donor(self.store, name="قريب متوافق",
                                     blood_type="A-", governorate="القاهرة")
        near_exact = make_donor(self.store, name="قريب نفس الفصيلة",
                                blood_type="A+", governorate="القاهرة")
        near_universal = make_donor(self.store, name="قريب O-",
                                    blood_type="O-", governorate="القاهرة")
        matches = self.store.find_matching_donors(self.request, TODAY)
        self.assertEqual([d.id for d in matches],
                         [near_exact.id, near_compatible.id,
                          near_universal.id, far_exact.id])

    def test_longest_rested_first_within_same_group(self):
        recent = make_donor(self.store, name="حديث",
                            last_donation_date=TODAY - timedelta(days=100))
        rested = make_donor(self.store, name="مستريح",
                            last_donation_date=TODAY - timedelta(days=400))
        matches = self.store.find_matching_donors(self.request, TODAY)
        self.assertEqual([d.id for d in matches], [rested.id, recent.id])


class DonationAndExpiryTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()

    def test_record_donation_adds_unit_with_42_day_expiry(self):
        donor = make_donor(self.store, blood_type="B+")
        unit = self.store.record_donation(donor.id, today=TODAY)
        self.assertEqual(unit.blood_type, "B+")
        self.assertEqual(unit.collected_date, TODAY)
        self.assertEqual(unit.expiry_date, TODAY + timedelta(days=42))
        self.assertEqual(donor.last_donation_date, TODAY)
        self.assertEqual(donor.donations_count, 4)
        # And the donor is now ineligible for the next 90 days.
        self.assertFalse(donor.is_eligible(TODAY))

    def test_ineligible_donor_cannot_donate(self):
        donor = make_donor(self.store, age=17)
        with self.assertRaises(ValueError):
            self.store.record_donation(donor.id, today=TODAY)
        self.assertEqual(self.store.units, [])

    def test_unit_expiry_and_near_expiry(self):
        old = self.store.add_unit("O+", "القاهرة", "القصر العيني",
                                  TODAY - timedelta(days=43))
        soon = self.store.add_unit("O+", "القاهرة", "القصر العيني",
                                   TODAY - timedelta(days=40))
        fresh = self.store.add_unit("O+", "القاهرة", "القصر العيني", TODAY)
        self.assertTrue(old.is_expired(TODAY))
        self.assertFalse(old.is_usable(TODAY))
        self.assertTrue(soon.is_near_expiry(TODAY))
        self.assertEqual(soon.days_to_expiry(TODAY), 2)
        self.assertFalse(fresh.is_near_expiry(TODAY))
        self.assertEqual(self.store.expire_units(TODAY), 1)
        self.assertEqual(old.status, "expired")


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()

    def test_fefo_earliest_expiry_first(self):
        request = self.store.create_request("القصر العيني", "القاهرة", "AB+", 2)
        fresh = self.store.add_unit("A+", "القاهرة", "القصر العيني",
                                    TODAY - timedelta(days=2))
        oldest = self.store.add_unit("O+", "القاهرة", "معهد ناصر",
                                     TODAY - timedelta(days=35))
        middle = self.store.add_unit("B+", "الجيزة", "أم المصريين",
                                     TODAY - timedelta(days=20))
        allocated = self.store.allocate(request.id, TODAY)
        self.assertEqual([u.id for u in allocated], [oldest.id, middle.id])
        self.assertEqual(fresh.status, "available")
        self.assertEqual(request.status, "fulfilled")

    def test_allocation_skips_incompatible_and_expired_units(self):
        request = self.store.create_request("القصر العيني", "القاهرة", "O-", 2)
        self.store.add_unit("O+", "القاهرة", "القصر العيني", TODAY)
        self.store.add_unit("O-", "القاهرة", "القصر العيني",
                            TODAY - timedelta(days=60))  # expired
        good = self.store.add_unit("O-", "الجيزة", "أم المصريين",
                                   TODAY - timedelta(days=5))
        allocated = self.store.allocate(request.id, TODAY)
        self.assertEqual([u.id for u in allocated], [good.id])
        self.assertEqual(request.status, "partial")
        self.assertEqual(request.units_remaining, 1)

    def test_allocating_fulfilled_request_is_noop(self):
        request = self.store.create_request("القصر العيني", "القاهرة", "O+", 1)
        self.store.add_unit("O+", "القاهرة", "القصر العيني", TODAY)
        self.store.add_unit("O+", "القاهرة", "معهد ناصر", TODAY)
        self.assertEqual(len(self.store.allocate(request.id, TODAY)), 1)
        self.assertEqual(self.store.allocate(request.id, TODAY), [])


class InventoryAndStatsTests(unittest.TestCase):
    def test_inventory_level_thresholds(self):
        self.assertEqual(inventory_level(0), "حرج")
        self.assertEqual(inventory_level(2), "حرج")
        self.assertEqual(inventory_level(3), "منخفض")
        self.assertEqual(inventory_level(5), "منخفض")
        self.assertEqual(inventory_level(6), "جيد")

    def test_inventory_counts_only_usable_units(self):
        store = Store()
        store.add_unit("O-", "القاهرة", "القصر العيني", TODAY)
        store.add_unit("O-", "القاهرة", "القصر العيني",
                       TODAY - timedelta(days=50))  # expired, not counted
        row = {r["blood_type"]: r for r in store.inventory(TODAY)}["O-"]
        self.assertEqual(row["units"], 1)
        self.assertEqual(row["level"], "حرج")
        self.assertTrue(row["alert"])

    def test_request_validation(self):
        store = Store()
        with self.assertRaises(ValueError):
            store.create_request("القصر العيني", "القاهرة", "O+", 0)
        with self.assertRaises(ValueError):
            store.create_request("القصر العيني", "القاهرة", "O+", 1,
                                 urgency="مستعجل جدًا")
        with self.assertRaises(ValueError):
            store.create_request("", "القاهرة", "O+", 1)

    def test_requests_sorted_by_urgency(self):
        store = Store()
        store.create_request("أ", "القاهرة", "O+", 1, urgency="عادي")
        critical = store.create_request("ب", "القاهرة", "O+", 1, urgency="حرج")
        store.create_request("ج", "القاهرة", "O+", 1, urgency="عاجل")
        self.assertEqual(store.sorted_requests()[0].id, critical.id)

    def test_seed_store_is_alive_and_consistent(self):
        store = create_seed_store(TODAY)
        stats = store.stats(TODAY)
        self.assertEqual(stats["total_donors"], 20)
        self.assertGreater(stats["eligible_donors"], 0)
        self.assertLess(stats["eligible_donors"], stats["total_donors"])
        self.assertGreater(stats["available_units"], 0)
        self.assertGreater(stats["near_expiry_units"], 0)
        self.assertEqual(stats["expired_units"], 1)
        self.assertEqual(stats["open_requests"], 5)
        self.assertEqual(stats["critical_requests"], 1)
        self.assertIn("O-", stats["critical_types"])
        inventory = {r["blood_type"]: r for r in store.inventory(TODAY)}
        self.assertEqual(set(inventory), set(BLOOD_TYPES))
        self.assertEqual(sum(r["units"] for r in inventory.values()),
                         stats["available_units"])


if __name__ == "__main__":
    unittest.main()
