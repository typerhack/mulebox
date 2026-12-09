"""worker/tool_path.py: a job finds what the owner finds in a shell on the node."""

import os
import subprocess

from mulebox.worker import tool_path


def shell_says(out_by_flags):
    calls = []

    def run(argv, env):
        calls.append((argv, env))
        result = out_by_flags.get(argv[1])
        if isinstance(result, Exception):
            raise result
        return result or ""
    return run, calls


def test_the_interactive_login_shell_is_read_after_the_mark():
    noise = "Welcome!\nPATH=/printed/by/a/profile\n"
    run, calls = shell_says({"-li": noise + "__mulebox_path__\nHOME=/home/alice\n"
                                            "PATH=/usr/local/go/bin:/usr/bin\nTERM=dumb\n"})
    assert tool_path.login_path(run, shell="/bin/bash") == ["/usr/local/go/bin", "/usr/bin"]
    argv, env = calls[0]
    assert argv[:2] == ["/bin/bash", "-li"] and "exec env" in argv[3]
    assert env["PATH"] == os.defpath and env["TERM"] == "dumb"  # not the service's own


def test_a_login_shell_alone_when_the_interactive_one_fails_and_none_when_both_do():
    run, calls = shell_says({"-li": subprocess.TimeoutExpired("bash", 5),
                             "-l": "__mulebox_path__\nPATH=/home/alice/.cargo/bin:/bin\n"})
    assert tool_path.login_path(run, shell="/bin/bash") == ["/home/alice/.cargo/bin", "/bin"]
    assert [argv[1] for argv, _ in calls] == ["-li", "-l"]
    run, _ = shell_says({"-li": "no mark\n", "-l": OSError("no such shell")})
    assert tool_path.login_path(run, shell="/bin/nosuch") is None


def test_the_order_job_path_login_service_then_usual_folders(tmp_path):
    (tmp_path / ".cargo" / "bin").mkdir(parents=True)
    path = tool_path.search_path(["/opt/tools"], ["/usr/local/go/bin", "/usr/bin", "relative",
                                                  ""], "/usr/bin:/bin:.", home=tmp_path)
    parts = path.split(os.pathsep)
    assert parts[:4] == ["/opt/tools", "/usr/local/go/bin", "/usr/bin", "/bin"]
    assert str(tmp_path / ".cargo" / "bin") in parts  # it exists, so it is tried
    assert "relative" not in parts and "." not in parts and "" not in parts  # never the job's own
    assert len(parts) == len(set(parts))


def test_tools_are_found_on_the_path(tmp_path):
    tool = tmp_path / "go"
    tool.write_text("#!/bin/sh\n")
    tool.chmod(0o755)
    assert tool_path.found(str(tmp_path)) == {"go": str(tool)}


def test_read_again_after_a_while_and_when_job_path_changes():
    now = [1000.0]
    reads = []

    def read():
        reads.append(now[0])
        return ["/usr/bin"]
    tools = tool_path.ToolPath(lambda: now[0], read=read, inherited=lambda: "/bin")
    assert tools.current([]).startswith("/usr/bin:/bin")
    now[0] += 60
    tools.current([])
    assert len(reads) == 1  # not every poll: a login shell takes half a second
    tools.current(["/opt/x"])
    now[0] += tool_path.REREAD_S
    assert tools.current(["/opt/x"]).startswith("/opt/x:/usr/bin")
    assert reads == [1000.0, 1060.0, 1060.0 + tool_path.REREAD_S]
