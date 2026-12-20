// Shared behaviour for every dashboard page (loaded by templates/base.html).
// Page-specific controls (chat form, test runner, health refresh, doc tree and
// doc links, config editor) are wired by their own template; binding them here
// as well made every action fire twice. Only bind elements no template owns.
document.addEventListener('DOMContentLoaded', () => {
    const navLinks = document.querySelectorAll('.nav-link');
    const page = location.pathname.split('/').pop() || 'index.html';
    const shortcuts = new Map();
    navLinks.forEach(link => {
        if (link.getAttribute('href') === page) {
            link.classList.add('active');
            link.setAttribute('aria-current', 'page');
        }
        if (link.dataset.shortcut) shortcuts.set(link.dataset.shortcut, link);
    });

    const menu = document.getElementById('site-menu');
    document.addEventListener('click', (event) => {
        if (menu.open && (!menu.contains(event.target) || event.target.closest('a[href]'))) {
            menu.open = false;
        }
    });

    const finderButton = document.getElementById('open-page-finder');
    const finder = document.getElementById('page-finder');
    const finderSupported = typeof finder.showModal === 'function';

    let openFinder;
    if (finderSupported) {
        const query = document.getElementById('page-finder-query');
        const status = document.getElementById('page-finder-status');
        const entries = Array.from(finder.querySelectorAll('[data-page-match]'), row => ({
            row,
            link: row.querySelector('a'),
            search: row.dataset.pageMatch.toLowerCase(),
        }));
        let matches = [];

        function filterPages() {
            const terms = query.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
            matches = [];
            for (const { row, link, search } of entries) {
                row.hidden = !terms.every(term => search.includes(term));
                if (!row.hidden) matches.push(link);
            }
            status.textContent = matches.length
                ? `${matches.length} ${matches.length === 1 ? 'page' : 'pages'}`
                : 'No pages match. Try a page or workflow name.';
        }

        openFinder = () => {
            const focused = document.activeElement;
            if (focused === document.body || menu.contains(focused)) finderButton.focus({ preventScroll: true });
            menu.open = false;
            query.value = '';
            filterPages();
            finder.showModal();
            query.focus();
        };
        finderButton.addEventListener('click', openFinder);
        finderButton.hidden = false;
        query.addEventListener('input', filterPages);

        finder.addEventListener('click', (event) => {
            if (event.target.closest('.finder-result') && !event.metaKey && !event.ctrlKey &&
                !event.shiftKey && !event.altKey) {
                finder.close();
            }
        });
        finder.addEventListener('keydown', (event) => {
            if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
            if (event.key === 'Escape') {
                event.preventDefault();
                finder.close();
                return;
            }
            const inQuery = event.target === query;
            const index = matches.indexOf(event.target);
            if (inQuery && event.key === 'Enter' && matches.length) {
                event.preventDefault();
                matches[0].click();
            } else if ((inQuery || index !== -1) && matches.length &&
                (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
                event.preventDefault();
                const next = inQuery ? (event.key === 'ArrowDown' ? 0 : matches.length - 1)
                    : index + (event.key === 'ArrowDown' ? 1 : -1);
                (matches[next] ?? query).focus();
            }
        });
    }

    document.addEventListener('keydown', (event) => {
        if (event.defaultPrevented || event.isComposing || document.querySelector('dialog[open]')) return;
        if (event.key === 'Escape' && menu.open) {
            if (menu.contains(event.target)) menu.querySelector('summary').focus();
            menu.open = false;
            return;
        }
        if (!event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.repeat) return;
        const target = event.target;
        if (target.isContentEditable || target.closest?.('input, select, textarea, [role="textbox"], [role="combobox"]')) {
            return;
        }

        // Option+digit and Option+K may produce different characters on macOS.
        if (openFinder && (event.code === 'KeyK' || event.key.toLowerCase() === 'k')) {
            event.preventDefault();
            openFinder();
            return;
        }
        const digit = /^Digit[0-9]$/.test(event.code) ? event.code.slice(-1) : event.key;
        const link = shortcuts.get(digit);
        if (link) {
            event.preventDefault();
            location.assign(link.href);
        }
    });

    // Script Execution Logic
    const scriptForms = document.querySelectorAll('.script-form');
    scriptForms.forEach(form => {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const btn = form.querySelector('button');
            const outputArea = document.getElementById(`output-${form.dataset.scriptId}`);
            const scriptName = form.dataset.scriptName;

            // Collect args if any (simple implementation: one input for all args)
            const argsInput = form.querySelector('input[name="args"]');
            const args = argsInput && argsInput.value ? argsInput.value.split(' ') : [];

            btn.disabled = true;
            btn.innerHTML = '<span class="loader"></span> Running...';
            outputArea.textContent = 'Executing...';
            outputArea.classList.remove('hidden');

            try {
                const response = await fetch('/api/execute', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ script: scriptName, args: args })
                });

                let data;
                try {
                    data = await response.json();
                } catch (_e) {
                    outputArea.textContent = `Server error: non-JSON response (HTTP ${response.status})`;
                    return;
                }

                if (data.success) {
                    outputArea.textContent = data.stdout + (data.stderr ? `\nSTDERR:\n${data.stderr}` : '');
                } else {
                    outputArea.textContent = `Error (${data.returncode}):\n${data.stderr}\n${data.stdout}`;
                }
            } catch (err) {
                outputArea.textContent = `Network Error: ${err.message}`;
            } finally {
                btn.disabled = false;
                btn.textContent = 'Run Script';
            }
        });
    });

    // An explicit refresh retains the server's refresh action and same-tab reload.
    const refreshBtn = document.getElementById('refresh-data-btn');
    if (refreshBtn && (location.protocol === 'http:' || location.protocol === 'https:')) {
        const refreshError = document.getElementById('dash-refresh-error');
        refreshBtn.hidden = false;
        refreshBtn.addEventListener('click', async () => {
            if (refreshBtn.hasAttribute('aria-disabled')) return;
            refreshBtn.setAttribute('aria-disabled', 'true');
            refreshBtn.textContent = 'Refreshing…';
            refreshError.textContent = '';

            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), 8000);
            try {
                const response = await fetch('/api/refresh', {
                    method: 'POST',
                    mode: 'same-origin',
                    redirect: 'error',
                    signal: controller.signal,
                });
                if (response.ok) {
                    location.reload();
                } else {
                    refreshError.textContent = `Refresh failed (HTTP ${response.status}).`;
                }
            } catch (error) {
                const detail = controller.signal.aborted ? 'Request timed out.' : error.message;
                refreshError.textContent = `Refresh failed: ${detail}`;
            } finally {
                clearTimeout(timer);
                refreshBtn.textContent = 'Refresh Data';
                refreshBtn.removeAttribute('aria-disabled');
            }
        });
    }
});
