(() => {
    "use strict";

    const dialog = document.getElementById("delete-dialog");
    const openButton = document.getElementById("detail-delete");
    const cancelButton = document.getElementById("delete-cancel");

    if (
        !dialog ||
        !openButton ||
        !cancelButton ||
        typeof dialog.showModal !== "function"
    ) {
        return;
    }

    openButton.hidden = false;

    openButton.addEventListener("click", () => {
        dialog.showModal();
    });

    cancelButton.addEventListener("click", () => {
        dialog.close();
    });
})();