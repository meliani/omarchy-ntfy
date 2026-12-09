import os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import ntfyctl

SAMPLE = """default-host: https://ntfy.example.org
default-user: alice
default-password: "secret"
subscribe:
  - topic: alerts
  - topic: https://ntfy.sh/public-topic
    user: ""
    password: ""
# trailing comment
"""


class ConfigTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp()
        os.write(fd, SAMPLE.encode())
        os.close(fd)

    def tearDown(self):
        os.unlink(self.path)

    def read(self):
        with open(self.path) as f:
            return f.read()

    def cfg(self):
        return ntfyctl.Config(self.path)

    def test_lists_topics(self):
        self.assertEqual([e["topic"] for e in self.cfg().entries()], ["alerts", "https://ntfy.sh/public-topic"])

    def test_disable_comments_whole_entry_and_enable_restores(self):
        c = self.cfg()
        c.set_enabled("https://ntfy.sh/public-topic", False)
        c.save()
        text = self.read()
        self.assertIn('#off     user: ""', text)
        self.assertFalse(self.cfg().find("https://ntfy.sh/public-topic")["enabled"])
        c = self.cfg()
        c.set_enabled("https://ntfy.sh/public-topic", True)
        c.save()
        self.assertEqual(self.read(), SAMPLE)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_add_keeps_credentials_off_other_hosts(self):
        c = self.cfg()
        c.add("builds")
        c.add("https://other.example.com/news")
        c.add("builds")  # no duplicate
        c.save()
        entries = self.cfg().entries()
        self.assertEqual([e["topic"] for e in entries][2:], ["builds", "https://other.example.com/news"])
        self.assertEqual(len(entries[2]["lines"]), 1)
        self.assertEqual(len(entries[3]["lines"]), 3)
        self.assertTrue(self.read().endswith("# trailing comment\n"))

    def test_remove(self):
        c = self.cfg()
        c.remove("https://ntfy.sh/public-topic")
        c.save()
        self.assertNotIn("password: \"\"", self.read())
        self.assertIn("default-password", self.read())

    def test_rejects_bad_topics(self):
        for bad in ["", "a b", "x;rm -rf ~", "http://ntfy.sh/a", "https://u:p@ntfy.sh/a", "https://ntfy.sh/a?x=1", "<b>x</b>"]:
            self.assertFalse(ntfyctl.valid_topic(bad), bad)
            with self.assertRaises(SystemExit):
                self.cfg().add(bad)
        self.assertTrue(ntfyctl.valid_topic("alerts-build_1"))

    def test_missing_subscribe_block(self):
        with open(self.path, "w") as f:
            f.write("default-host: https://ntfy.sh\n")
        c = self.cfg()
        c.add("one")
        c.save()
        self.assertEqual(self.read(), "default-host: https://ntfy.sh\nsubscribe:\n  - topic: one\n")


if __name__ == "__main__":
    unittest.main()
