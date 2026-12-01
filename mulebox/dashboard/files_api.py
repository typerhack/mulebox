"""A job's kept files as one download (docs/design.md, Files back; interfaces-m2.md, Kept files).

    GET /api/jobs/<id>/files.tar.gz

The pack the worker made, `<staging>/files/<job_id>.tar.gz`, exactly as `mulebox fetch` gets
it, as an attachment. Read-only: the job id is checked, the pack is opened inside the staging
folder with no symlink followed (coordinator/files.py `pack`), and nothing in it is unpacked or
served as a page. 404 for an unknown job, one that kept nothing, and a pack that went after
`files_days`.
"""

from __future__ import annotations

import asyncio
from contextlib import ExitStack

from aiohttp import web

from mulebox.coordinator import files
from mulebox.coordinator.errors import NotFound
from mulebox.dashboard import keys

CHUNK = 256 * 1024
GONE = "this job has no kept files here: it kept none, or they went after files_days\n"


async def download(request: web.Request) -> web.StreamResponse:
    data = request.app[keys.DATA]
    job_id = request.match_info["job_id"]
    if not await asyncio.to_thread(data.kept_job, job_id):
        raise web.HTTPNotFound(text=GONE)
    with ExitStack() as stack:
        try:
            handle, size = stack.enter_context(files.pack(data.staging, job_id))
        except NotFound:
            raise web.HTTPNotFound(text=GONE) from None
        response = web.StreamResponse(headers={
            "Content-Type": "application/gzip", "Content-Length": str(size),
            "Content-Disposition": f'attachment; filename="mulebox-files-{job_id}.tar.gz"'})
        await response.prepare(request)
        try:
            while chunk := await asyncio.to_thread(handle.read, CHUNK):
                await response.write(chunk)
        except (ConnectionResetError, ConnectionError):
            pass
        return response
