'use strict';

const byId = (name) => document.getElementById(`tender-${name}`);
const draft = new Map();
const reasons = {
    ocr_unverified: 'OCR text needs verification',
    bilingual_conflict: 'English and Hindi values differ',
    bilingual_needs_review: 'Compare bilingual clause versions',
    text_needs_review: 'Extracted text needs review',
    translation_needs_review: 'Hindi translation needs review'
};
const initial = new URLSearchParams(location.search);
let selected = initial.get('job') || '';
let page = Math.max(1, parseInt(initial.get('page'), 10) || 1);
let rendered = '';
let refreshing = false;
let refreshQueued = false;
let refreshTimer;

async function fetchJson(path, options) {
    const response = await fetch(`/v1/tenders${path}`, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || payload.detail || `Request failed (${response.status}).`);
    return payload;
}

function post(path, value) {
    return fetchJson(path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(value)
    });
}

function showError(error) {
    byId('error').hidden = !error;
    byId('error').textContent = error ? error.message : '';
}

function add(parent, tag, value) {
    const item = document.createElement(tag);
    if (value) item.textContent = value;
    parent.append(item);
    return item;
}

function showClauses(clauses, job, currentPage) {
    const fingerprint = JSON.stringify([job.id, currentPage, job.error, job.stage, job.release_available, clauses]);
    if (fingerprint === rendered) return;
    rendered = fingerprint;
    const panel = byId('clauses');
    panel.replaceChildren();
    if (!clauses.length) add(panel, 'p', 'No saved clauses on this page.');
    for (const clause of clauses) {
        const card = add(panel, 'article');
        card.className = 'tender-clause';
        add(card, 'h3', clause.state === 'held' ? reasons[clause.reason] || 'Needs review' :
            clause.state === 'analyzed' ? 'Analyzed clause' : 'Awaiting analysis');
        add(card, 'p', clause.text);
        if (clause.approved) add(card, 'p', `Reviewed text · ${clause.approved}`);
        if (clause.translation) add(card, 'p', `English translation · ${clause.translation}`);
        for (const other of clause.alternatives || []) {
            add(card, 'p', `Other version · Page ${other.page} · ${other.text}`);
        }
        if (clause.state === 'held' && job.stage !== 'extracting' && job.release_available) {
            const form = add(card, 'form');
            const label = add(form, 'label', 'Confirmed or corrected clause');
            const field = add(label, 'textarea');
            field.required = true;
            field.maxLength = 4000;
            field.value = draft.get(clause.id) ?? clause.approved ?? clause.translation ?? clause.text;
            field.addEventListener('input', () => draft.set(clause.id, field.value));
            const submit = add(form, 'button', 'Save and analyze');
            form.addEventListener('submit', async (event) => {
                event.preventDefault();
                submit.disabled = true;
                try {
                    await post(`/${job.id}/clauses/${clause.id}/approve`, { text: field.value });
                    draft.delete(clause.id);
                    showError(null);
                    await refresh();
                } catch (error) {
                    showError(error);
                } finally {
                    submit.disabled = false;
                }
            });
        }
        if (clause.state === 'analyzed' && !clause.recommendations.length) add(card, 'p', 'No supported match.');
        for (const result of clause.recommendations) {
            add(card, 'h4', `${result.standard_id.code} · ${result.title}`);
            for (const evidence of result.evidence || []) {
                const details = add(card, 'details');
                add(details, 'summary', `Source evidence · page ${evidence.absolute_page_start ?? 'unavailable'}`);
                add(details, 'p', evidence.text);
            }
        }
    }
}

async function refresh() {
    if (refreshing) {
        refreshQueued = true;
        return;
    }
    clearTimeout(refreshTimer);
    refreshing = true;
    let nextRefresh = 15000;
    try {
        const jobs = await fetchJson('');
        const menu = byId('sessions');
        if (menu.options.length !== jobs.length + 1 || jobs.some((job, i) => menu.options[i + 1]?.value !== job.id)) {
            menu.replaceChildren(new Option('Select a tender', ''));
            jobs.forEach((job) => menu.add(new Option(job.filename, job.id)));
        }
        menu.value = selected;
        byId('job').hidden = !selected || !jobs.some((item) => item.id === selected);
        if (byId('job').hidden) return;
        const active = selected;
        const job = await fetchJson(`/${active}`);
        if (active !== selected) return;
        if ((job.pause_pending || (!job.paused && !job.error && job.stage !== 'complete'))
            && job.release_available) {
            nextRefresh = 1800;
        }
        page = Math.max(1, Math.min(job.total, page));
        const currentPage = page;
        const status = job.error || (job.pause_pending ? 'Pausing after current step' : job.paused ? 'Paused' :
            job.stage === 'complete' ? 'Processing complete' :
            job.stage === 'analyzing' ? 'Analyzing clauses' : 'Extracting pages');
        const counts = job.counts;
        byId('name').textContent = job.filename;
        byId('state').textContent = `${status}. ${job.next_page - 1}/${job.total} pages saved. ${counts.analyzed || 0} analyzed. ${counts.held || 0} held. Corpus ${job.release}.${
            job.release_available ? '' : ' Mount the original corpus to continue.'}`;
        byId('progress').max = job.total;
        byId('progress').value = job.next_page - 1;
        const control = byId('control');
        control.hidden = job.stage === 'complete' || !job.release_available;
        control.textContent = job.paused || job.error ? 'Resume' : 'Pause after current step';
        control.onclick = async () => {
            try {
                await post(`/${active}/control`, { action: job.paused || job.error ? 'resume' : 'pause' });
                await refresh();
            } catch (error) {
                showError(error);
            }
        };
        if (document.activeElement !== byId('page')) byId('page').value = currentPage;
        byId('page').max = job.total;
        byId('prev').disabled = page <= 1;
        byId('next').disabled = page >= job.total;
        const base = `/${active}/pages/${currentPage}`;
        const image = byId('preview');
        const src = `/v1/tenders${base}/preview`;
        if (image.getAttribute('src') !== src) {
            image.alt = `Original PDF page ${currentPage}`;
            image.src = src;
        }
        const warning = job.warnings.find((item) => item.number === currentPage)?.warning;
        byId('page-warning').hidden = !warning;
        byId('page-warning').textContent = warning || '';
        const clauses = await fetchJson(base);
        if (active === selected && currentPage === page) showClauses(clauses, job, currentPage);
    } catch (error) {
        showError(error);
    } finally {
        refreshing = false;
        refreshTimer = setTimeout(refresh, refreshQueued ? 0 : nextRefresh);
        refreshQueued = false;
    }
}

function changeView(job, number) {
    selected = job;
    page = number;
    rendered = '';
    byId('clauses').replaceChildren();
    byId('preview').removeAttribute('src');
    byId('page-warning').hidden = true;
    const address = new URL(location.href);
    if (job) {
        address.searchParams.set('job', job);
        address.searchParams.set('page', String(number));
    } else {
        address.searchParams.delete('job');
        address.searchParams.delete('page');
    }
    history.replaceState(null, '', address);
    refresh();
}

byId('sessions').addEventListener('change', (event) => changeView(event.target.value, 1));
byId('page').addEventListener('change', (event) => changeView(selected, parseInt(event.target.value, 10) || 1));
byId('prev').addEventListener('click', () => changeView(selected, page - 1));
byId('next').addEventListener('click', () => changeView(selected, page + 1));
byId('upload').addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    showError(null);
    try {
        const data = new FormData();
        data.append('file', byId('file').files[0]);
        const result = await fetchJson('', { method: 'POST', body: data });
        event.target.reset();
        changeView(result.id, 1);
    } catch (error) {
        showError(error);
    } finally {
        button.disabled = false;
    }
});
refresh();
