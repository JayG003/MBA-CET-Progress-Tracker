(() => {
    "use strict";

    const THEME_TOKENS = {
        raw: "--chart-raw",
        movingAverage: "--chart-moving-average",
        target: "--chart-target",
        easy: "--chart-easy",
        medium: "--chart-medium",
        hard: "--chart-hard",
        text: "--chart-text",
        grid: "--chart-grid",
        panel: "--panel-background",
        primaryText: "--text-primary",
        border: "--border"
    };

    function getPalette() {
        const styles = getComputedStyle(document.documentElement);
        const palette = {};

        for (const [key, token] of Object.entries(THEME_TOKENS)) {
            const value = styles.getPropertyValue(token).trim();

            if (!value) {
                throw new Error("Missing chart theme token: " + token);
            }

            palette[key] = value;
        }

        return palette;
    }

    function themeAxis(axis, palette) {
        return {
            ...axis,
            ticks: { ...axis.ticks, color: palette.text },
            grid: { ...axis.grid, color: palette.grid },
            title: { ...axis.title, color: palette.text },
            border: { ...axis.border, color: palette.grid }
        };
    }

    function createChart(canvas, config) {
        const Chart = window.Chart;

        if (typeof Chart !== "function") {
            throw new Error("Local Chart.js library is not loaded.");
        }

        if (!(canvas instanceof HTMLCanvasElement)) {
            throw new TypeError("A canvas element is required.");
        }

        if (!config || !["line", "bar"].includes(config.type)) {
            throw new TypeError(
                "Expected a line or bar chart configuration."
            );
        }

        const { labels, datasets } = config.data ?? {};

        if (!Array.isArray(labels) || !Array.isArray(datasets)) {
            throw new TypeError(
                "Chart labels and datasets must be arrays."
            );
        }

        for (const dataset of datasets) {
            if (!Array.isArray(dataset?.data)
                || dataset.data.length !== labels.length
                || !dataset.data.every(value =>
                    value === null || Number.isFinite(value))) {

                throw new TypeError(
                    "Each dataset must contain one finite number or null per label."
                );
            }
        }

        const existing = Chart.getChart(canvas);

        const hasData = datasets.some(dataset =>
            dataset.data.some(value => value !== null)
        );

        if (!hasData) {
            existing?.destroy();
            return null;
        }

        const palette = getPalette();
        const options = config.options ?? {};
        const scales = options.scales ?? {};
        const plugins = options.plugins ?? {};

        const chartConfig = {
            ...config,

            data: {
                ...config.data,
                labels: [...labels],
                datasets: datasets.map(dataset => ({
                    ...dataset,
                    data: [...dataset.data]
                }))
            },

            options: {
                ...options,
                responsive: true,
                maintainAspectRatio: false,
                color: palette.text,

                scales: {
                    ...scales,
                    x: themeAxis(scales.x ?? {}, palette),
                    y: themeAxis(scales.y ?? {}, palette)
                },

                plugins: {
                    ...plugins,

                    legend: plugins.legend === false ? false : {
                        ...plugins.legend,
                        labels: {
                            ...plugins.legend?.labels,
                            color: palette.text
                        }
                    },

                    tooltip: plugins.tooltip === false ? false : {
                        ...plugins.tooltip,
                        backgroundColor: palette.panel,
                        titleColor: palette.primaryText,
                        bodyColor: palette.primaryText,
                        footerColor: palette.primaryText,
                        borderColor: palette.border,
                        borderWidth: 1
                    }
                }
            }
        };

        existing?.destroy();

        return new Chart(canvas, chartConfig);
    }

    window.CETCharts = Object.freeze({
        getPalette,
        createChart
    });
})();