// Run with node --test tests/dashboard.test.js. No browser or network required.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname, '../static/js/dashboard.js'), 'utf8');

async function submit(kg) {
    let payload;
    const context = vm.createContext({
        document: { querySelectorAll: () => [], getElementById: () => ({ addEventListener() {} }) },
        fetch: () => new Promise(() => {}), // suspend the initial auth check
        capture: body => { payload = JSON.parse(body); },
        kg
    });
    vm.runInContext(script, context);
    await vm.runInContext(`
        selectedDate = '2026-01-15';
        selectedParts = ['klata'];
        updateWeight('klata', 'kg', kg);
        showToast = closeModal = fetchMonthWorkouts = fetchDashboard = renderCalendar = () => {};
        authFetch = async (_, options) => { capture(options.body); return { ok: true }; };
        saveWorkout()
    `, context);
    return payload;
}

for (const [input, expected] of [[0, 0], ['0', 0], [12.5, 12.5], ['12,5', 12.5], ['', '']]) {
    test(`saveWorkout preserves kg from ${JSON.stringify(input)}`, async () => {
        assert.equal((await submit(input)).weight_data.klata.kg, expected);
    });
}

test('invalid input cannot silently clear or truncate a weight', async () => {
    assert.equal(await submit('12kg'), undefined);
});
