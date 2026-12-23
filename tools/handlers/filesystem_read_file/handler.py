"""Manifest-loaded handler."""

async def run(params, service):
    return await service['read_file'](params)
