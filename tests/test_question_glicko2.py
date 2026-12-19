import unittest
from app.logic.glicko2 import Rating, update_rating
from scripts.rebuild_question_ratings import calculate_ratings


class Glicko2Tests(unittest.TestCase):
    def test_glickman_reference_example(self):
        result = update_rating(Rating(1500, 200, 0.06), [
            (Rating(1400, 30, 0.06), 1),
            (Rating(1550, 100, 0.06), 0),
            (Rating(1700, 300, 0.06), 0),
        ])
        self.assertAlmostEqual(result.value, 1464.06, delta=0.02)
        self.assertAlmostEqual(result.deviation, 151.52, delta=0.02)
        self.assertAlmostEqual(result.volatility, 0.05999, delta=0.00001)

    def test_answer_updates_both_sides_from_same_initial_state(self):
        initial = Rating()
        winner = update_rating(initial, [(initial, 1)])
        loser = update_rating(initial, [(initial, 0)])
        self.assertGreater(winner.value, initial.value)
        self.assertLess(loser.value, initial.value)
        self.assertAlmostEqual(winner.value - initial.value, initial.value - loser.value)
        self.assertLess(winner.deviation, initial.deviation)

    def test_initial_rating_and_replay(self):
        self.assertEqual(Rating().value, 1000)
        answers = [(1, 10, True), (2, 10, False), (1, 11, False)]
        players, questions, count = calculate_ratings(answers)
        self.assertEqual(count, 3)
        self.assertEqual(set(players), {1, 2})
        self.assertEqual(set(questions), {10, 11})
        self.assertGreater(questions[11].value, 1000)
        self.assertEqual((players, questions, count), calculate_ratings(answers))
        first_player = update_rating(Rating(), [(Rating(), 1)])
        self.assertEqual(players[1], update_rating(first_player, [(Rating(), 0)]))

    def test_rating_scale_translation(self):
        a = update_rating(Rating(1500, 200, 0.06), [(Rating(1600, 100, 0.06), 1)])
        b = update_rating(Rating(1000, 200, 0.06), [(Rating(1100, 100, 0.06), 1)])
        self.assertAlmostEqual(a.value - b.value, 500)
        self.assertAlmostEqual(a.deviation, b.deviation)


if __name__ == '__main__':
    unittest.main()
