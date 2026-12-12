import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';

const source = await readFile(new URL('../static/js/modules/config.js', import.meta.url), 'utf8');
const stored = {
    dolphinPath: 'launch', isoPath: 'local', savePath: 'save',
    memoryEnginePath: 'other', refreshInterval: 1001
};

async function panel(t, admin = false) {
    const ids = ['dolphin-path', 'iso-path', 'save-path', 'refresh-interval'];
    if (!admin) ids.push('memory-engine-path');
    const inputs = Object.fromEntries(ids.map(id => [id, {value: ''}]));
    const clicks = [];
    const button = {
        addEventListener(type, fn) {
            assert.equal(type, 'click');
            clicks.push(fn);
        }
    };
    const previousDocument = globalThis.document;
    const previousFetch = globalThis.fetch;
    t.after(() => {
        if (previousDocument === undefined) delete globalThis.document;
        else globalThis.document = previousDocument;
        globalThis.fetch = previousFetch;
    });
    const notices = [];
    globalThis.document = {
        getElementById: id => id === 'save-config-button' ? button : inputs[id]
    };
    globalThis.fetch = async (url, opts) => {
        assert.equal(url, '/api/config');
        assert.equal(opts.cache, 'no-store');
        return Response.json(stored);
    };
    const moduleUrl = 'data:text/javascript;base64,' + Buffer.from(source).toString('base64');
    const {default: api} = await import(moduleUrl + '#' + encodeURIComponent(t.name));
    api.initSaveButton((...args) => notices.push(args));
    api.initSaveButton();
    assert.equal(clicks.length, 1);
    assert.equal(button.disabled, true);
    return {api, button, inputs, click: clicks[0], notices};
}

test('admin sends only changed values, preserving absent and shared fields', async t => {
    const {api, inputs, click} = await panel(t, true);
    await api.loadConfig();
    assert.equal(inputs['save-path'].value, 'save');
    assert.equal(inputs['refresh-interval'].value, 1.001);
    const sent = [];
    globalThis.fetch = async (url, opts) => {
        sent.push([url, opts.method, JSON.parse(opts.body)]);
        return Response.json({success: true});
    };
    inputs['save-path'].value = 'edited';
    assert.equal(await click(), true);
    assert.equal(await click(), true);
    assert.deepEqual(sent, [['/api/config', 'POST', {save_file_path: 'edited'}]]);
    assert.deepEqual(api.getAllConfig(), {...stored, savePath: 'edited'});
});

test('failed save preserves draft when the dropdown is reopened and permits retry', async t => {
    const {api, inputs, click, button, notices} = await panel(t);
    await api.loadConfig();
    inputs['memory-engine-path'].value = 'draft';
    let posts = 0;
    globalThis.fetch = async (url, opts) => {
        assert.equal(opts.method, 'POST');
        assert.deepEqual(JSON.parse(opts.body), {memory_engine_path: 'draft'});
        posts++;
        return Response.json({success: posts > 1}, {status: posts === 1 ? 500 : 200});
    };
    const failed = click();
    assert.equal(button.disabled, true);
    assert.equal(click(), undefined);
    assert.equal(await failed, false);
    assert.equal(button.disabled, false);
    assert.equal(notices.at(-1)[1], 'error');
    await api.loadConfig();
    assert.equal(api.getConfig('memoryEnginePath'), 'other');
    assert.equal(inputs['memory-engine-path'].value, 'draft');
    assert.equal(await click(), true);
    assert.equal(api.getConfig('memoryEnginePath'), 'draft');
    assert.equal(posts, 2);
});

test('failed load and invalid intervals cannot submit a form', async t => {
    const {api, button, inputs, click} = await panel(t);
    const get = globalThis.fetch;
    globalThis.fetch = async () => { throw new Error('offline'); };
    assert.equal(await api.loadConfig(), null);
    assert.equal(button.disabled, true);
    assert.equal(click(), undefined);
    globalThis.fetch = get;
    await api.loadConfig();
    assert.equal(button.disabled, false);
    let posts = 0;
    globalThis.fetch = async (url, opts) => {
        posts++;
        assert.deepEqual(JSON.parse(opts.body), {refresh_interval: 1500});
        return Response.json({success: true});
    };
    for (const value of ['', 'NaN', '0', '-1', '1.0004', '999999999']) {
        inputs['refresh-interval'].value = value;
        assert.equal(await click(), false);
    }
    assert.equal(posts, 0);
    inputs['refresh-interval'].value = '1.5';
    assert.equal(await click(), true);
    assert.equal(posts, 1);
});
