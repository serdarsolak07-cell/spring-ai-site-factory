"""Manifest-loaded handler."""

async def run(params, service):
    return await service['delete_file'](params)
