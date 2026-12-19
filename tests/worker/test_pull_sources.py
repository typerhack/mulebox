"""worker/pull_sources.py: a claimed job's image sources (M16.17)."""

from mulebox.worker import pull_sources


def test_none_or_a_bad_list_means_docker_hub_as_before():
    assert pull_sources.for_job({}, False) == (None, ())
    assert pull_sources.for_job({"image_sources": ["http://x.example.com"]}, False) == (None, ())
    assert pull_sources.for_job({"image_sources": ["docker.io", "m.example.com"]}, False) == (
        ["docker.io", "m.example.com"], ())


def test_a_job_from_away_pulls_only_from_public_mirrors(monkeypatch):
    addresses = {"m.example.com": ["93.184.216.34"], "lan.example.com": ["192.168.1.50"]}
    monkeypatch.setattr(pull_sources, "registry_problem", lambda hosts: None if all(
        not addresses[h][0].startswith("192.") for h in hosts) else "private")
    found, notes = pull_sources.for_job(
        {"image_sources": ["lan.example.com", "docker.io", "m.example.com"]}, True)
    assert found == ["docker.io", "m.example.com"]
    assert notes == ("sent from away: images not pulled from lan.example.com: private",)
