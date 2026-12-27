(() => {
    "use strict";

    const shell = document.querySelector(".app-shell");

    const sidebar = document.getElementById(
        "app-sidebar"
    );

    const toggle = document.getElementById(
        "navigation-toggle"
    );

    const navigation = document.getElementById(
        "main-navigation"
    );

    if (!shell || !sidebar || !toggle || !navigation) {
        return;
    }

    const narrow = window.matchMedia(
        "(max-width: 760px)"
    );

    const themeSelector = document.getElementById("theme");

    const focusKey = "cet-tracker.nav-focus";

    const sidebarKey = "cet-tracker.desktop-sidebar";


    /* Temporary browser preferences */

    function readSession(key) {
        try {
            return sessionStorage.getItem(key);
        } catch {
            return null;
        }
    }

    function writeSession(key, value) {
        try {
            sessionStorage.setItem(key, value);
        } catch {
            // Navigation still works without session storage.
        }
    }

    function removeSession(key) {
        try {
            sessionStorage.removeItem(key);
        } catch {
            // Focus restoration is unavailable.
        }
    }


    /* Sidebar expansion and collapse */

    function setExpanded(expanded) {

        if (
            !expanded
            && document.activeElement?.classList.contains("brand")
        ) {
            toggle.focus();
        }

        shell.dataset.sidebar = expanded
            ? "expanded"
            : "compact";

        const label = expanded
            ? "Collapse navigation"
            : "Expand navigation";

        toggle.setAttribute(
            "aria-expanded",
            String(expanded)
        );

        toggle.setAttribute("aria-label", label);

        toggle.title = label;
    }

    function isExpanded() {
        return shell.dataset.sidebar === "expanded";
    }

    function syncNavigation() {

        setExpanded(
            !narrow.matches
            && readSession(sidebarKey) !== "compact"
        );
    }

    toggle.hidden = false;

    toggle.addEventListener("click", () => {

        const expanded = !isExpanded();

        setExpanded(expanded);

        if (!narrow.matches) {

            writeSession(
                sidebarKey,
                expanded ? "expanded" : "compact"
            );

        }
    });

    narrow.addEventListener(
        "change",
        syncNavigation
    );


    /* Close expanded narrow sidebar when leaving it */

    function closeNarrowSidebar(event) {

        if (
            narrow.matches
            && isExpanded()
            && !sidebar.contains(event.target)
        ) {
            setExpanded(false);
        }
    }

    document.addEventListener(
        "focusin",
        closeNarrowSidebar
    );

    document.addEventListener(
        "click",
        closeNarrowSidebar
    );

    document.addEventListener("keydown", (event) => {

        if (
            event.key === "Escape"
            && narrow.matches
            && isExpanded()
        ) {

            setExpanded(false);
            toggle.focus();

        }

    });


    /* Remember activated navigation link */

    navigation.addEventListener("click", (event) => {

        const link = event.target.closest("a.nav-link");

        if (
            !link
            || event.defaultPrevented
            || event.button !== 0
            || event.ctrlKey
            || event.metaKey
            || event.shiftKey
            || event.altKey
        ) {
            return;
        }

        const url = new URL(link.href);

        writeSession(
            focusKey,
            url.pathname + url.search
        );
    });


        /* Apply selected theme automatically */

    if (themeSelector?.form) {

        themeSelector.addEventListener("change", () => {

            writeSession(
                focusKey,
                "theme:" + window.location.pathname
            );

            themeSelector.form.requestSubmit();

        });

    }


    /* Restore navigation and theme selector focus */

    syncNavigation();

    const pendingFocus = readSession(focusKey);

    removeSession(focusKey);

    if (
        themeSelector
        && pendingFocus === "theme:" + window.location.pathname
    ) {

        themeSelector.focus({ preventScroll: true });

    } else if (
        pendingFocus
        === window.location.pathname + window.location.search
    ) {

        const current = navigation.querySelector(
            '[aria-current="page"]'
        );

        if (current) {
            current.focus({ preventScroll: true });
        }

    }

})();