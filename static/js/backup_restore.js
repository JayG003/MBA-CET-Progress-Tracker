"use strict";

const restoreDialog = document.getElementById(
    "restore-dialog"
);

const restoreOpen = document.getElementById(
    "preview-restore-button"
);

const restoreCancel = document.getElementById(
    "restore-cancel"
);

const restoreInput = document.getElementById(
    "restore-confirmation"
);

const restoreSubmit = document.getElementById(
    "restore-submit"
);

if (
    restoreDialog &&
    restoreOpen &&
    restoreCancel &&
    restoreInput &&
    restoreSubmit
) {

    const syncConfirmation = () => {

        restoreSubmit.disabled =
            restoreInput.value !== "RESTORE";

    };

    restoreOpen.addEventListener("click", () => {

        restoreInput.value = "";

        syncConfirmation();

        restoreDialog.showModal();

    });

    restoreInput.addEventListener(
        "input",
        syncConfirmation
    );

    restoreCancel.addEventListener("click", () => {

        restoreDialog.close();

    });

    restoreDialog.addEventListener("close", () => {

        restoreInput.value = "";

        syncConfirmation();

        restoreOpen.focus();

    });

}