const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../../frontend/js/api.js'), 'utf8');

function makeClient() {
    const globals = {
        CONFIG: { API_BASE_URL: '', ENDPOINTS: { ANALYZE: '/get_result' } },
        console: { warn() {} },
        window: {}
    };
    vm.runInNewContext(source, globals);
    return globals.window.apiClient;
}

test('v1 citations use physical page fields and leave missing pages unknown', async () => {
    const client = makeClient();
    client._fetchWithTimeout = async () => ({
        result_state: 'recommendations',
        recommendations: [
            { evidence: [{ absolute_page_start: 18, absolute_page_end: 19 }] },
            { evidence: [] }
        ]
    });

    const result = await client.analyzeSpecification('wind load');
    assert.equal(result.recommendations[0].source.page_start, 18);
    assert.equal(result.recommendations[0].source.page_end, 19);
    assert.equal(result.recommendations[1].source.page_start, null);
});

test('a timed out analysis never submits a duplicate legacy request', async () => {
    const client = makeClient();
    const error = new Error('Request timed out');
    client.analyzeSpecificationV1 = async () => { throw error; };
    client.analyzeSpecificationLegacy = async () => assert.fail('Duplicate request');
    await assert.rejects(client.analyzeSpecification('wind load'), error);
});

test('older servers can still use the legacy analysis route', async () => {
    const client = makeClient();
    client.analyzeSpecificationV1 = async () => {
        throw Object.assign(new Error('Not found'), { status: 404 });
    };
    client.analyzeSpecificationLegacy = async (text) => text;
    assert.equal(await client.analyzeSpecification('wind load'), 'wind load');
});
