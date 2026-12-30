(() => {
    "use strict";

    const form = document.getElementById("mock-form");

    if (!form) {
        return;
    }

    const fields = [...form.querySelectorAll("[data-mark]")];

    const totalOutput =
        document.getElementById("mock-total");

    const percentageOutput =
        document.getElementById("mock-percentage");

    const progress =
        document.getElementById("mock-progress");

    const message =
        document.getElementById("mock-preview-message");

    const maxTotal = Number(form.dataset.maxTotal);

    function refreshPreview() {
        let total = 0;
        let complete = fields.length > 0;

        for (const field of fields) {

            const error =
                document.getElementById(field.id + "-error");

            field.setCustomValidity("");

            const value = field.value;
            const score = Number(value);

            const invalid = field.validity.badInput
                || (value !== "" && (
                    !/^[0-9]+$/.test(value)
                    || !Number.isInteger(score)
                    || score < Number(field.min)
                    || score > Number(field.max)
                ));

            if (invalid) {

                const text = "Enter a whole number from "
                    + field.min + " to " + field.max + ".";

                field.setCustomValidity(text);
                field.setAttribute("aria-invalid", "true");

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
                    total += score;
                }
            }
        }

        totalOutput.textContent = complete
            ? String(total)
            : "—";

        percentageOutput.textContent = complete
            ? (total / maxTotal * 100).toFixed(2) + "%"
            : "—";

        progress.hidden = !complete;

        progress.value = complete
            ? total
            : 0;

        message.hidden = complete;
    }

    for (const field of fields) {
        field.addEventListener("input", refreshPreview);
    }

    refreshPreview();
})();