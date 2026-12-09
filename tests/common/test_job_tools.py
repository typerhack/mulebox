"""common/job_tools.py: the tools a job's command starts with."""

from mulebox.common.job_tools import tools_in


def test_the_first_word_of_each_part():
    assert tools_in("go test ./...") == ["go"]
    assert tools_in("CI=1 cargo test && cargo clippy -- -D warnings") == ["cargo"]
    assert tools_in("uv run pytest -q; npm ci | tee log") == ["uv", "npm"]
    assert tools_in("env FOO=1 make -j4") == ["make"]


def test_quoted_text_a_path_and_unknown_words_are_not_tools():
    assert tools_in("python3 -c 'import a && go'") == ["python3"]
    assert tools_in("./gradlew test") == []
    assert tools_in("bash -c 'go test'") == []
    assert tools_in("echo 'unclosed") == []
