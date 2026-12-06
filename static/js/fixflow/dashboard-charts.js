/* FixFlow pilot dashboard charts — Chart.js with theme + RTL awareness. */
(function () {
    'use strict';

    var FIXFLOW = window.FixFlow || (window.FixFlow = {});
    var registry = (FIXFLOW.charts = FIXFLOW.charts || { instances: [] });

    function destroyAll() {
        registry.instances.forEach(function (chart) {
            try { chart.destroy(); } catch (e) { /* already gone */ }
        });
        registry.instances = [];
    }

    function css(name) {
        return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    }

    function readData(id) {
        var el = document.getElementById(id);
        if (!el) { return null; }
        try { return JSON.parse(el.textContent); } catch (e) { return null; }
    }

    function render() {
        if (!window.Chart) { return; }
        destroyAll();

        var rtl = document.documentElement.dir === 'rtl';
        Chart.defaults.font.family = css('--ff-font-sans') || 'Manrope, sans-serif';
        Chart.defaults.font.size = 12;
        Chart.defaults.color = css('--ff-text-secondary') || '#344256';
        Chart.defaults.borderColor = css('--ff-border-subtle') || '#E1E7EF';

        var sales = readData('ff-sales-data') || [];
        var repairs = readData('ff-repairs-data') || [];

        var salesCanvas = document.getElementById('ff-sales-chart');
        if (salesCanvas) {
            if (!sales.length) {
                salesCanvas.closest('.content').querySelector('[data-ff-chart-fallback]').hidden = false;
                salesCanvas.closest('.content').querySelector('[data-ff-chart-fallback]').textContent =
                    salesCanvas.getAttribute('aria-label');
                salesCanvas.remove();
            } else {
                registry.instances.push(new Chart(salesCanvas, {
                    type: 'bar',
                    data: {
                        labels: sales.map(function (d) { return d.date_display || d.date; }),
                        datasets: [{
                            label: salesCanvas.getAttribute('aria-label'),
                            data: sales.map(function (d) { return d.total; }),
                            backgroundColor: css('--ff-action-primary') || '#2677F5',
                            borderRadius: 4,
                            maxBarThickness: 36
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false } },
                        scales: {
                            y: { beginAtZero: true, ticks: { rtl: rtl } },
                            x: { ticks: { rtl: rtl } }
                        }
                    }
                }));
            }
        }

        var repairsCanvas = document.getElementById('ff-repairs-chart');
        if (repairsCanvas) {
            if (!repairs.length) {
                repairsCanvas.closest('.content').querySelector('[data-ff-chart-fallback]').hidden = false;
                repairsCanvas.closest('.content').querySelector('[data-ff-chart-fallback]').textContent =
                    repairsCanvas.getAttribute('aria-label');
                repairsCanvas.remove();
            } else {
                var palette = [
                    css('--ff-action-primary') || '#2677F5',
                    css('--ff-action-accent') || '#F28A32',
                    css('--ff-status-success') || '#178A50',
                    css('--ff-status-warning') || '#B97A0F',
                    css('--ff-status-danger') || '#D64550',
                    css('--ff-status-info') || '#0E7C9B'
                ];
                registry.instances.push(new Chart(repairsCanvas, {
                    type: 'doughnut',
                    data: {
                        labels: repairs.map(function (d) { return d.status; }),
                        datasets: [{
                            data: repairs.map(function (d) { return d.count; }),
                            backgroundColor: repairs.map(function (d, i) { return palette[i % palette.length]; }),
                            borderWidth: 0
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        cutout: '62%',
                        plugins: { legend: { position: rtl ? 'bottom' : 'right', rtl: rtl } }
                    }
                }));
            }
        }
    }

    document.addEventListener('fixflow:theme-changed', render);
    document.addEventListener('DOMContentLoaded', render);
})();
