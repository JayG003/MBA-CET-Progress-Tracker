(() => {
    "use strict";

    const form = document.getElementById("goals-form");

    if (!form) {
        return;
    }

    const fields = [
        ...form.querySelectorAll("[data-goal-target]")
    ];

    const totalOutput = document.getElementById(
        "goals-preview-total"
    );

    const percentOutput = document.getElementById(
        "goals-preview-percent"
    );

    const message = document.getElementById(
        "goals-preview-message"
    );

    const maxTotal = Number(form.dataset.maxTotal);
    const saveButton = document.getElementById("goals-save");

    function refreshPreview() {

        let total = 0;
        let complete = fields.length === 4;

        for (const field of fields) {

            const error = document.getElementById(
                field.id + "-error"
            );

            const value = field.value;
            const target = Number(value);

            field.setCustomValidity("");

            const invalid = field.validity.badInput
                || (value !== "" && (
                    !/^[0-9]+$/.test(value)
                    || !Number.isInteger(target)
                    || target < Number(field.min)
                    || target > Number(field.max)
                ));

            if (invalid) {

                const text = "Enter a whole number from "
                    + field.min + " to " + field.max + ".";

                field.setCustomValidity(text);

                field.setAttribute(
                    "aria-invalid",
                    "true"
                );

                error.textContent = text;
                error.hidden = false;

                complete = false;

            } else {

                field.removeAttribute("aria-invalid");

                error.textContent = "";
                error.hidden = true;

                if (value === "") {

                    complete = false;

                } else {

                    total += target;

                }
            }
        }

        totalOutput.textContent = complete
            ? String(total)
            : "—";

        percentOutput.textContent = complete
            ? (total / maxTotal * 100).toFixed(2) + "%"
            : "—";

        message.hidden = complete;
        saveButton.disabled = !complete;
        return complete;
    }

    for (const field of fields) {

        field.addEventListener(
            "input",
            refreshPreview
        );
    }

    form.addEventListener("submit", event => {

        if (saveButton.disabled || !refreshPreview()) {

            event.preventDefault();
            return;

        }

        saveButton.disabled = true;

    });

    window.addEventListener(
        "pageshow",
        refreshPreview
    );

    refreshPreview();

})();