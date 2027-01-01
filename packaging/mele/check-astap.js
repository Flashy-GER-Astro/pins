// Run from the patched Touch-N-Stars checkout using its own Node test loader.
import assert from 'node:assert/strict';
import test from 'node:test';
import { freshPinia, installBrowserGlobals } from './src/test-helpers/browserEnv.js';

installBrowserGlobals();
const { default: api } = await import('@/services/apiPinsService');
const { useAstapDatabases } = await import('@/composables/useAstapDatabases');
const { astapJobDatabaseId, coveringDatabase, fieldOfViewDeg, recommendAstapDatabase } =
  await import('@/utils/astapDatabases');

test('MeLE reports only complete catalogs and invalidates stale results', async (t) => {
  freshPinia();
  const state = useAstapDatabases();
  const inventory = [
    { databaseId: 'D20', installed: true },
    { databaseId: 'D80', installed: false },
  ];
  const get = t.mock.method(api, 'getAstapStarDatabases', async () => ({ packages: inventory }));
  await state.refresh();
  assert.deepEqual(state.installed.value.map((p) => p.databaseId), ['D20']);
  assert.deepEqual(state.installable.value.map((p) => p.databaseId), ['D80']);
  get.mock.mockImplementation(async () => ({ packages: [inventory[1]] }));
  await state.refresh();
  assert.equal(state.hasInstalled.value, false);
  get.mock.mockImplementation(async () => { throw new Error('offline'); });
  await assert.rejects(state.refresh(), /offline/);
  assert.equal(state.hasInstalled.value, null);
  assert.equal(state.installed.value.length, 0);
});

test('MeLE default, optical coverage and job recovery', () => {
  assert.equal(recommendAstapDatabase(null), 'D20');
  const fov = fieldOfViewDeg({ focalLengthMm: 200, pixelSizeUm: 2.9, widthPx: 2000, heightPx: 1500 });
  assert.equal(coveringDatabase(recommendAstapDatabase(fov), ['D20']), 'D20');
  assert.equal(coveringDatabase(recommendAstapDatabase(0.3), ['D20']), null);
  assert.equal(astapJobDatabaseId({ databaseId: 'G05' }), 'G05');
  assert.equal(astapJobDatabaseId({ jobId: 'wifi' }), null);
});
