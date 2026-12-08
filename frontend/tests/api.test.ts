import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../src/types';

afterEach(() => vi.unstubAllGlobals());

it('loads delivery data from the workbench API', async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ jobs: [] }));
  vi.stubGlobal('fetch', fetch);
  await expect(api('/delivery')).resolves.toEqual({ jobs: [] });
  expect(fetch).toHaveBeenCalledWith('/api/delivery', undefined);
});

it('shows the server message when a resume preview cannot be exported', async () => {
  const fetch = vi.fn().mockResolvedValue(Response.json({ detail: '简历版本已变化' }, { status: 409 }));
  vi.stubGlobal('fetch', fetch);
  await expect(api('/delivery/export', { method: 'POST' })).rejects.toThrow('简历版本已变化');
});

it('shows the HTTP status when the server returns a non-JSON error', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('Unavailable', { status: 503 })));
  await expect(api('/delivery')).rejects.toThrow('HTTP 503');
});
