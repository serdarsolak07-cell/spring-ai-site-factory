"""Manifest-loaded handler."""

async def run(params, service):
    return await service['check_project'](params)
