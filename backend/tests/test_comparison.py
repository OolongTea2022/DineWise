import copy
import json
import unittest

from app.services.comparison import compare_restaurants


def restaurant(business_id: str, **changes: object) -> dict:
    result = {
        "id": business_id, "name": business_id, "rating": 4.5,
        "price": "$$", "review_count": 100,
        "coordinates": {"latitude": 0, "longitude": 0},
    }
    result.update(changes)
    return result


class ComparisonTests(unittest.TestCase):
    def test_directions_and_difference(self) -> None:
        result = compare_restaurants(
            restaurant("a"), restaurant("b", rating=4, price="$", review_count=200)
        )["metrics"]
        self.assertEqual(result["rating"]["preferred_id"], "a")
        self.assertEqual(result["price_level"]["preferred_id"], "b")
        self.assertEqual(result["review_count"]["preferred_id"], "b")
        self.assertEqual(result["rating"]["difference"], 0.5)

    def test_ties(self) -> None:
        metrics = compare_restaurants(restaurant("a"), restaurant("b"))["metrics"]
        for key in ("rating", "price_level", "review_count"):
            self.assertEqual(metrics[key]["status"], "equal")
            self.assertIsNone(metrics[key]["preferred_id"])
            self.assertEqual(metrics[key]["difference"], 0)

    def test_missing_does_not_win(self) -> None:
        result = compare_restaurants({"id": "a"}, restaurant("b"))
        for metric in result["metrics"].values():
            self.assertEqual(metric["status"], "unavailable")
            self.assertIsNone(metric["preferred_id"])
            self.assertIsNone(metric["difference"])
            self.assertIn("a", metric["missing_ids"])
        self.assertEqual(result["restaurants"][0]["name"], "a")

    def test_both_missing(self) -> None:
        result = compare_restaurants({"id": "a"}, {"id": "b"})
        self.assertEqual(result["metrics"]["rating"]["missing_ids"], ["a", "b"])

    def test_invalid_metrics(self) -> None:
        for value in (None, "4", True, -1, 6, float("nan"), float("inf"), 10**400):
            with self.subTest(value=value):
                result = compare_restaurants(restaurant("a", rating=value), restaurant("b"))
                self.assertIsNone(result["metrics"]["rating"]["left"])
                json.dumps(result, allow_nan=False)
        for value in (True, -1, 1.5, "100", None):
            result = compare_restaurants(restaurant("a", review_count=value), restaurant("b"))
            self.assertIsNone(result["metrics"]["review_count"]["left"])
        for value in ("", "$$$$$", 2, [], None):
            result = compare_restaurants(restaurant("a", price=value), restaurant("b"))
            self.assertIsNone(result["metrics"]["price_level"]["left"])

    def test_zero_is_not_missing(self) -> None:
        result = compare_restaurants(restaurant("a", review_count=0), restaurant("b"))
        self.assertEqual(result["metrics"]["review_count"]["left"], 0)
        self.assertEqual(result["metrics"]["review_count"]["status"], "different")

    def test_distance_same_origin(self) -> None:
        result = compare_restaurants(
            restaurant("a"),
            restaurant("b", coordinates={"latitude": 0, "longitude": 1}),
            user_location={"latitude": 0, "longitude": 0},
        )
        metric = result["metrics"]["distance_m"]
        self.assertEqual(metric["left"], 0)
        self.assertAlmostEqual(metric["right"], 111194.9266, delta=0.1)
        self.assertEqual(metric["preferred_id"], "a")
        self.assertEqual(result["distance_basis"], "straight_line")

    def test_distance_without_origin(self) -> None:
        result = compare_restaurants(restaurant("a", distance=20), restaurant("b", distance=50))
        self.assertEqual(result["metrics"]["distance_m"]["status"], "unavailable")

    def test_invalid_coordinates(self) -> None:
        for value in (None, {}, {"latitude": 91, "longitude": 0}, "invalid"):
            result = compare_restaurants(
                restaurant("a", coordinates=value), restaurant("b"),
                user_location={"latitude": 0, "longitude": 0},
            )
            self.assertIsNone(result["metrics"]["distance_m"]["left"])
        with self.assertRaises(ValueError):
            compare_restaurants(restaurant("a"), restaurant("b"), user_location={})

    def test_reject_duplicate_and_invalid_ids(self) -> None:
        for value in (None, "", " ", 12):
            with self.assertRaises(ValueError):
                compare_restaurants({"id": value}, restaurant("b"))
        with self.assertRaises(ValueError):
            compare_restaurants(restaurant("a"), restaurant(" a "))
        with self.assertRaises(ValueError):
            compare_restaurants(None, restaurant("b"))

    def test_inputs_unchanged(self) -> None:
        left, right = restaurant("a"), restaurant("b")
        before = copy.deepcopy((left, right))
        compare_restaurants(left, right)
        self.assertEqual((left, right), before)

    def test_swap_symmetry(self) -> None:
        left, right = restaurant("a"), restaurant("b", rating=3)
        ab = compare_restaurants(left, right)["metrics"]["rating"]
        ba = compare_restaurants(right, left)["metrics"]["rating"]
        self.assertEqual(ab["preferred_id"], ba["preferred_id"])
        self.assertEqual(ab["difference"], -ba["difference"])


if __name__ == "__main__":
    unittest.main()
