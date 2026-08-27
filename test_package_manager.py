import unittest

from package_manager import format_stars, parse_ss_output


class PackageManagerTests(unittest.TestCase):
    def test_parse_search_output_with_description_and_installed_marker(self):
        packages = parse_ss_output(
            "extra/kitty 0.36.4-1 [installed]\n"
            "    A fast, feature-rich terminal emulator\n"
            "community/example 1.0-1\n"
            "    An example package\n",
            "repo",
        )

        self.assertEqual([package.name for package in packages], ["kitty", "example"])
        self.assertEqual(packages[0].description, "A fast, feature-rich terminal emulator")
        self.assertTrue(packages[0].installed)
        self.assertFalse(packages[1].installed)
        self.assertEqual(packages[1].source, "repo")

    def test_format_stars(self):
        self.assertIsNone(format_stars(None))
        self.assertEqual(format_stars(42), "★ 42")
        self.assertEqual(format_stars(1_200), "★ 1.2k")
        self.assertEqual(format_stars(1_500_000), "★ 1.5m")


if __name__ == "__main__":
    unittest.main()
