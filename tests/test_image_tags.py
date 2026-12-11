import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("image_tags", ROOT / "scripts/image_tags.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ImageTagsTests(unittest.TestCase):
    def plan(self, **overrides):
        options = dict(event="push", ref="refs/heads/main", sha="a" * 40,
                       image="madflojo/ubuntu-build", tags=["v22.04", "v24.04"],
                       release_tag="", image_sha="", validate_only=False)
        options.update(overrides)
        return module.plan(**options)

    def test_main_only_updates_unstable(self):
        result = self.plan()
        self.assertTrue(result["publish"])
        self.assertEqual(result["tags"], ["ghcr.io/madflojo/ubuntu-build:unstable",
                                           "docker.io/madflojo/ubuntu-build:unstable"])

    def test_delayed_main_does_not_overwrite_newer_unstable(self):
        self.assertFalse(self.plan(main_sha="b" * 40)["publish"])

    def test_pull_requests_never_publish_even_with_release_inputs(self):
        with self.assertRaises(ValueError):
            self.plan(event="pull_request", ref="refs/pull/7/merge",
                      image_sha="a" * 40, release_tag="v24.4.1")
        result = self.plan(event="pull_request", ref="refs/pull/7/merge")
        self.assertFalse(result["publish"])
        self.assertTrue(all(":sha-" in tag for tag in result["tags"]))

    def test_older_tag_omits_entire_latest_reference(self):
        result = self.plan(ref="refs/tags/v22.04")
        self.assertEqual(result["tags"], ["ghcr.io/madflojo/ubuntu-build:v22.04",
                                           "docker.io/madflojo/ubuntu-build:v22.04"])

    def test_legacy_and_semver_tags_share_numeric_ordering(self):
        for ref in ["refs/tags/v24.04", "refs/tags/v24.4.1", "refs/tags/v24.10.0"]:
            with self.subTest(ref=ref):
                result = self.plan(ref=ref, tags=["v24.04", "unrelated"])
                self.assertEqual(sum(tag.endswith(":latest") for tag in result["tags"]), 2)
        self.assertFalse(any(t.endswith(":latest") for t in self.plan(
            ref="refs/tags/v24.9.0", tags=["v24.10.0"])["tags"]))

    def test_prereleases_do_not_change_latest(self):
        result = self.plan(ref="refs/tags/v25.0.0-rc.1")
        self.assertFalse(any(tag.endswith(":latest") for tag in result["tags"]))

    def test_image_version_tag_length_limit(self):
        prefix = "v24.4.2-"
        for length in (127, 128):
            tag = prefix + "a" * (length - len(prefix))
            with self.subTest(length=length):
                result = self.plan(ref="refs/tags/" + tag)
                self.assertEqual(result["tags"], [
                    "ghcr.io/madflojo/ubuntu-build:" + tag,
                    "docker.io/madflojo/ubuntu-build:" + tag])
        too_long = prefix + "a" * (129 - len(prefix))
        for options in (dict(ref="refs/tags/" + too_long),
                        dict(event="workflow_dispatch", release_tag=too_long,
                             image_sha="b" * 40)):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "128"):
                self.plan(**options)
        with self.assertRaisesRegex(ValueError, "128"):
            module.version("v" + "1" * 124 + ".1.1")

    def test_reusable_release_takes_precedence_over_main_context(self):
        result = self.plan(release_tag="v24.4.1", image_sha="b" * 40)
        self.assertEqual(result["sha"], "b" * 40)
        self.assertIn("ghcr.io/madflojo/ubuntu-build:v24.4.1", result["tags"])
        self.assertFalse(any(tag.endswith(":unstable") for tag in result["tags"]))

    def test_proposal_validation_cannot_publish(self):
        result = self.plan(image_sha="b" * 40, validate_only=True)
        self.assertFalse(result["publish"])
        self.assertEqual(result["sha"], "b" * 40)

    def test_incomplete_or_untrusted_inputs_fail_closed(self):
        for options in [dict(release_tag="v24.4.1"), dict(image_sha="b" * 40),
                        dict(event="workflow_dispatch"), dict(sha="bad"),
                        dict(ref="refs/heads/feature"), dict(ref="refs/tags/vbad"),
                        dict(release_tag="v1.0.0;touch bad", image_sha="b" * 40),
                        dict(event="workflow_dispatch", ref="refs/heads/feature",
                             release_tag="v24.4.1", image_sha="b" * 40)]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.plan(**options)

    def test_existing_annotated_tag_must_match_source_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            subprocess.run(["git", "init", "-q", directory], check=True)
            git = lambda *args: subprocess.check_output(["git", "-C", directory, *args], text=True).strip()
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "fixture")
            sha = git("rev-parse", "HEAD")
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "tag.gpgsign=false", "tag", "-a", "v24.4.1", "-m", "release")
            module.verify_source(sha, "v24.4.1", directory)
            git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "later commit")
            later = git("rev-parse", "HEAD")
            with self.assertRaisesRegex(ValueError, "do not match"):
                module.verify_source(later, "v24.4.1", directory)
            with self.assertRaises(ValueError):
                module.verify_source("b" * 40, "v24.4.1", directory)
            with self.assertRaises(ValueError):
                module.verify_source(sha, "v24.4.2", directory)

    def test_release_configuration_keeps_existing_history_boundary(self):
        config = json.loads((ROOT / "release-please-config.json").read_text())
        versions = json.loads((ROOT / ".release-please-manifest.json").read_text())
        self.assertEqual(config["bootstrap-sha"], "460b0dead9aab76161267615453dbef1e74ab59f")
        self.assertEqual(config["packages"]["."]["release-type"], "simple")
        self.assertEqual(versions["."], (ROOT / "version.txt").read_text().strip())


if __name__ == "__main__":
    unittest.main()
