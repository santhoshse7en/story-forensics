"""python3 benchmarks/sfb_v1/test_sfb_v1.py   Reading rules of fetch_wikipedia.py. No network."""
import pathlib, sys, unittest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from fetch_wikipedia import CAT, clean, remake_links  # noqa: E402

titles = lambda t: [a for _, a, _ in remake_links(clean(t))]


class Reading(unittest.TestCase):
    def test_link_after_the_words(self):
        self.assertEqual(titles("It stars [[Actor]]. It is a remake of the 1987 film ''[[Mr. India (1987 film)|Mr. India]]''."), ["Mr. India (1987 film)"])

    def test_source_of_the_source_is_not_read(self):
        self.assertEqual(titles("It is a remake of [[A]], itself a remake of [[B]]."), ["A"])
        self.assertEqual(titles("It is a remake of [[A]] which itself is based on [[B]]."), ["A"])
        self.assertEqual(titles("An adaptation of [[A]], which itself is a remake of [[B]]."), [])

    def test_later_remakes_of_this_film_are_not_sources(self):
        self.assertEqual(titles("It was remade in Hindi as [[Bar]]."), [])

    def test_templates_and_references_are_removed(self):
        self.assertEqual(titles("{{Infobox|x={{y|[[Z]]}}}}<ref>a remake of [[Q]]</ref>It is a remake of<!-- [[W]] --> [[A]]."), ["A"])

    def test_categories(self):
        self.assertEqual(CAT.match("Assamese-language remakes of Malayalam films").groups(), ("Assamese", "Malayalam"))
        self.assertIsNone(CAT.match("Remakes of Indian films"))


if __name__ == "__main__":
    unittest.main()
