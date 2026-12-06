"""The relay's nginx file loads after the owner's sites (mulebox/relay/paths.py)."""

from pathlib import PurePosixPath

from mulebox.relay import paths


def test_the_nginx_file_sorts_after_the_owners_sites_so_it_never_becomes_the_default():
    name = PurePosixPath(paths.NGINX_ENABLED).name
    for site in ("default", "example.com", "example.com.conf", "www", "zone", "zabbix.conf"):
        assert sorted([site, name])[-1] == name, site
    assert {PurePosixPath(p).name for p in
            (paths.NGINX_AVAILABLE, paths.NGINX_ENABLED, paths.NGINX_CONFD)} == {name}
