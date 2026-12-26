"""Tests for sites.py: the sites whose terms ban bots, and one address for each site."""

from __future__ import annotations

import unittest


class NeverRead(unittest.TestCase):
    """Sites whose terms ban bots are never read, and research is blocked from the same list."""

    def test_the_list_holds_the_four_sites_and_their_country_domains(self) -> None:
        from rolecrawl import sites

        for site in (
            "linkedin.com",
            "lnkd.in",
            "indeed.com",
            "indeed.co.uk",
            "glassdoor.com",
            "glassdoor.de",
            "levels.fyi",
        ):
            with self.subTest(site):
                self.assertIn(site, sites.NEVER_READ)

    def test_research_is_blocked_from_exactly_the_never_read_list(self) -> None:
        from rolecrawl import ai, ai_anthropic, sites

        question = ai.Ask(rules="rules", prompt="prompt", model="sonnet", searches=1)
        for tool in ai_anthropic.web_tools(question):
            with self.subTest(tool["name"]):
                self.assertEqual(tool["blocked_domains"], list(sites.NEVER_READ))
                self.assertIn("levels.fyi", tool["blocked_domains"])

    def test_a_site_and_its_subdomains_are_never_read_and_a_lookalike_is(self) -> None:
        from rolecrawl import sites

        for url in (
            "https://www.levels.fyi/jobs",
            "https://uk.linkedin.com/jobs/view/1",
            "HTTPS://WWW.Indeed.Co.UK/x",
            "https://www.indeed.fr/",
            "https://www.linkedin.cn/",
            "https://%6cinkedin.com/",
            "https://www%2Elinkedin.com/",
            "https://linkedin.com%3A443/",
            "https://linkedin.com./",
            "https://linkedin%E3%80%82com/",
            "https://linkedin\u3002com/",
            "https://\uff4c\uff49nkedin.com/",
            "https://linked\u00adin.com/",
            "https://me@LinkedIn.com:443/",
            "https://%69ndeed.fr/",
        ):
            with self.subTest(url):
                self.assertTrue(sites.never_read(url))
        for url in (
            "https://notlinkedin.com/",
            "https://linkedin.com.example.org/",
            "https://acme.example/linkedin.com",
            "https://glassdoor.example.com/",
            "https://glassdoor.com.example.org/",
            "https://myglassdoor.nl/",
            "https://glassdoor.software/",
            "https://levels.nl/",
            "https://indeed.acme.io/",
        ):
            with self.subTest(url):
                self.assertFalse(sites.never_read(url))

    def test_glassdoor_is_never_read_in_any_country(self) -> None:
        from rolecrawl import sites

        endings = [
            "co.in",
            "nl",
            "it",
            "at",
            "be",
            "ch",
            "sg",
            "co.nz",
            "com.hk",
            "com.br",
            "com.mx",
            "com.ar",
            "pt",
            "se",
            "pl",
            "co.za",
            "dk",
            "fi",
            "co.jp",
            "com.tr",
        ]
        for ending in endings:
            with self.subTest(ending):
                self.assertTrue(sites.never_read(f"https://www.glassdoor.{ending}/Job/x"))
                self.assertTrue(sites.never_read(f"https://glassdoor.{ending}"))


if __name__ == "__main__":
    unittest.main()


class OwnPort(unittest.TestCase):
    """An address that writes out the port of its own scheme is the same address without it."""

    def test_only_the_port_of_its_own_scheme_is_dropped_from_an_address(self) -> None:
        from rolecrawl import sites

        for written, plain in {
            "https://acme.example:443/jobs?at=1:443": "https://acme.example/jobs?at=1:443",
            "HTTP://Acme.example:80": "HTTP://Acme.example",
            "https://acme.example:/jobs": "https://acme.example/jobs",
            "https://acme.example:0443#top": "https://acme.example#top",
            "http://[2606:2800:21f:cb07::1]:80/": "http://[2606:2800:21f:cb07::1]/",
            "https://acme.example./jobs": "https://acme.example/jobs",
            "https://acme.example.:443": "https://acme.example",
            "https://acme.example.:8443/": "https://acme.example:8443/",
        }.items():
            with self.subTest(written):
                self.assertEqual(sites.without_own_port(written), plain)
        for other in (
            "https://acme.example:80/",
            "http://acme.example:443/",
            "https://acme.example:8443/",
            "https://acme.example/a:443/b",
            "https://[2606:2800:21f:cb07::443]/",
            "https://acme.example/a./b.",
        ):
            with self.subTest(other):
                self.assertEqual(sites.without_own_port(other), other)

    def test_an_address_that_hides_its_port_or_a_letter_of_its_host_is_no_web_address(self) -> None:
        from rolecrawl import sites

        odd = "%3A443 :+443 :4_43 :08080 :\uff14\uff14\uff13 %2e"
        for host in (
            "%61cme.example",
            "acme.example: 443",
            *(f"acme.example{end}" for end in odd.split()),
            "[::1]%3A443",
            "[::1]:+443",
        ):
            with self.subTest(host):
                self.assertFalse(sites.is_web(f"https://{host}/jobs"))
        for url in (
            "https://acme.example:8443",
            "HTTP://acme.example/50%25-off:+1",
            "https://[2606:2800:21f:cb07::1]/",
            "https://[2606:2800:21f:cb07::1]:8443/",
            "https://caf%C3%A9.example?at=%3A443",
            "http://[fe80::1%eth0]:8080/",  # your own, for notify_url
            "http://[fe80::1%25eth0]:8080/",
        ):
            with self.subTest(url):
                self.assertTrue(sites.is_web(url))
