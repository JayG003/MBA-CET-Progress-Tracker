(() => {
    "use strict";

    const prefix = document.getElementById("analytics-chart-data")
        ? "analytics"
        : "dashboard";

    const source = document.getElementById(prefix + "-chart-data");

    const canvas = document.getElementById(prefix + "-score-chart");

    const container = document.getElementById(prefix + "-chart-container");

    const status = document.getElementById(prefix + "-chart-status");

    if (!source || !canvas || !container || !status) {
        return;
    }

    try {

        const data = JSON.parse(source.textContent);
        const rows = data.rows;

        const palette = CETCharts.getPalette();

        const markers = {
            Easy: "circle",
            Medium: "rectRot",
            Hard: "triangle"
        };

        const colours = {
            Easy: palette.easy,
            Medium: palette.medium,
            Hard: palette.hard
        };

        const datasets = [

            {
                label: "Raw score",

                data: rows.map(row => row.total),

                borderColor: palette.raw,
                backgroundColor: palette.raw,

                pointStyle: rows.map(
                    row => markers[row.difficulty]
                ),

                pointBackgroundColor: rows.map(
                    row => colours[row.difficulty]
                ),

                pointBorderColor: rows.map(
                    row => colours[row.difficulty]
                ),

                pointRadius: 5,
                pointHoverRadius: 7,
                tension: 0
            },

            {
                label: data.window + "-mock moving average",

                data: rows.map(row => row.mean),

                borderColor: palette.movingAverage,
                backgroundColor: palette.movingAverage,

                borderDash: [6, 4],

                pointStyle: "rect",

                pointBackgroundColor: rows.map(
                    row => row.provisional
                        ? palette.panel
                        : palette.movingAverage
                ),

                pointBorderColor: palette.movingAverage,

                pointRadius: rows.map(
                    row => row.provisional ? 6 : 4
                ),

                tension: 0
            }

        ];

        if (rows.some(row => row.target !== null)) {

            datasets.push({

                label: "Applicable goal",

                data: rows.map(row => row.target),

                borderColor: palette.target,
                backgroundColor: palette.target,

                borderDash: [2, 4],

                pointStyle: "cross",
                pointRadius: 4,

                spanGaps: false,
                tension: 0

            });

        }

        if (data.general_target !== null) {

            datasets.push({

                label: "General reference",

                data: rows.map(
                    () => data.general_target
                ),

                borderColor: palette.text,
                backgroundColor: palette.text,

                borderDash: [10, 5],

                pointRadius: rows.length === 1 ? 3 : 0,

                tension: 0

            });

        }

        container.hidden = false;

        const chart = CETCharts.createChart(canvas, {

            type: "line",

            data: {

                labels: rows.map(
                    row => row.date + " · #" + row.id
                ),

                datasets

            },

            options: {

                animation: false,

                interaction: {
                    mode: "index",
                    intersect: false
                },

                scales: {

                    x: {

                        title: {
                            display: true,
                            text: "Mock date / ID"
                        },

                        ticks: {
                            maxTicksLimit: 8
                        }

                    },

                    y: {

                        min: 0,
                        max: data.maximum_marks,

                        title: {
                            display: true,
                            text: "Marks"
                        }

                    }

                },

                plugins: {

                    tooltip: {

                        callbacks: {

                            title(items) {

                                const row = rows[
                                    items[0].dataIndex
                                ];

                                return [
                                    row.date + " · #" + row.id,
                                    row.name,
                                    row.institute
                                        + " · "
                                        + row.difficulty
                                ];

                            },

                            afterBody(items) {

                                const row = rows[
                                    items[0].dataIndex
                                ];

                                return [

                                    "Raw total: "
                                        + row.total
                                        + "/"
                                        + data.maximum_marks,

                                    "Sample: "
                                        + row.count
                                        + (
                                            row.provisional
                                                ? " (provisional)"
                                                : ""
                                        ),

                                    "Applicable goal: "
                                        + (
                                            row.target === null
                                                ? "Not set"
                                                : row.target
                                                    + "/"
                                                    + data.maximum_marks
                                                    + " ("
                                                    + row.scope
                                                    + ")"
                                        )

                                ];

                            }

                        }

                    }

                }

            }

        });

        if (!chart) {
            container.hidden = true;
            return;
        }

        status.hidden = true;

    } catch (error) {

        container.hidden = true;
        status.hidden = false;

        console.error(
            "Unable to render score trend.",
            error
        );

    }

})();