"""The dashboard from away (M27.22; design.md, The dashboard from away): this dev machine serves the
page to itself, on 127.0.0.1, and gets the facts from the node through the relay as the device it is.

- `feed`: the node's `board` stream, held open while a page is, and told to every page.
- `facts`: a job, its log and the history, asked when a page needs them.
- `door`: the key in the address a click opens, traded once for a cookie.
- `server`: the page's routes.
- `running`: one server a dev machine: found, or started and left running.
"""
