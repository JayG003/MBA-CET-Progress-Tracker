(() => {
    "use strict";

    const controls = document.getElementById(
        "history-comparison-controls"
    );

    const status = document.getElementById(
        "history-comparison-status"
    );

    const clearButton = document.getElementById(
        "history-comparison-clear"
    );

    const compareButton = document.getElementById(
        "history-comparison-submit"
    );

    const choices = Array.from(
        document.querySelectorAll(
            "#mock-history-table .history-compare-choice"
        )
    );

    if (
        !controls ||
        !status ||
        !clearButton ||
        !compareButton ||
        choices.length < 2
    ) {
        return;
    }

    const limit = 2;

    function updateSelection() {

        const selected = choices.filter(
            choice => choice.checked
        );

        selected.slice(limit).forEach(choice => {
            choice.checked = false;
        });

        const count = Math.min(selected.length, limit);

        for (const choice of choices) {

            choice.disabled = count === limit && !choice.checked;

            choice.closest("tr").classList.toggle(
                "is-compare-selected",
                choice.checked
            );
        }

        status.textContent = `${count} of ${limit} selected`;

        clearButton.disabled = count === 0;

        compareButton.disabled = count !== limit;
    }

    for (const choice of choices) {

        choice.checked = choice.defaultChecked;
        choice.hidden = false;

        choice.addEventListener(
            "change",
            updateSelection
        );
    }

    clearButton.addEventListener("click", () => {

        for (const choice of choices) {
            choice.checked = false;
        }

        updateSelection();

        choices[0].focus();
    });

    controls.hidden = false;

    updateSelection();

})();