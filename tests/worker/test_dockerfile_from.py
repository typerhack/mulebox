"""worker/dockerfile_from.py: the images a project's builds start from (M16.17)."""

from mulebox.worker.dockerfile_from import build_images, from_images

FILE = """# syntax=docker/dockerfile:1
ARG PHP=8.3
ARG BASE
FROM --platform=linux/amd64 composer:2 AS vendor
RUN composer install
FROM php:${PHP}-fpm \\
    AS app
COPY --from=vendor /app /app
FROM app AS test
FROM ${BASE} AS later
FROM scratch AS empty
"""


def test_each_stage_s_base_once_with_its_args_filled_and_stages_left_out():
    assert from_images(FILE) == ["composer:2", "php:8.3-fpm"]
    assert from_images(FILE, {"PHP": "8.2", "BASE": "debian:12"}) == [
        "composer:2", "php:8.2-fpm", "debian:12"]


def test_stages_after_the_target_are_not_read():
    assert from_images(FILE, {"BASE": "debian:12"}, target="vendor") == ["composer:2"]


def test_builds_read_only_inside_the_checkout(tmp_path):
    src = tmp_path / "src"
    (src / "api").mkdir(parents=True)
    (src / "api" / "Dockerfile").write_text("FROM python:3.12-slim\n")
    (tmp_path / "Outside").write_text("FROM secret:1\n")
    model = {"services": {
        "api": {"build": {"context": str(src / "api")}},
        "web": {"build": {"context": str(src), "dockerfile_inline": "FROM node:20\n"}},
        "evil": {"build": {"context": str(src), "dockerfile": "../Outside"}},
        "remote": {"build": {"context": "https://example.com/app.git"}},
        "db": {"image": "postgres:16"}}}
    assert build_images(model, src) == ["python:3.12-slim", "node:20"]
