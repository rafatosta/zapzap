// Hides WhatsApp Web's Meta AI entry in the navigation rail and its "Ask Meta
// AI" tile on the start screen. The rail entry is the only button of the
// rail's primary section that shows an image instead of an icon, so CSS alone
// hides it from the first frame. The tile is recognizable only by the <title>
// of its icon, which CSS cannot read, so a MutationObserver marks it as it is
// inserted: the callback runs before the next frame is painted, so the tile is
// never drawn. No timers, and no observer while the option is off.
(() => {
    if (window.__zapzapHideMetaAi) {
        window.__zapzapHideMetaAi.setEnabled(true);
        return;
    }

    const MARK = "data-zapzap-meta-ai";
    const TILE_GROUP = '[data-testid="intro-panel-empty-state-action-tile-group"]';
    const META_AI_ICON = /logo-meta-ai/;
    const RAIL_ENTRY =
        '[data-testid="navbar-primary-section"] div:has(> span > div > [data-navbar-item] img)';
    const RULES =
        `[${MARK}], ${RAIL_ENTRY}, ` +
        `[data-testid="navbar-primary-section"] hr:has(+ div > span > div > [data-navbar-item] img)` +
        " { display: none !important; }";

    const sheet = new CSSStyleSheet();
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];

    function markTiles(group) {
        for (const tile of group.children) {
            const title = tile.querySelector("svg title");
            // Unmarks too, in case React reuses the node for another tile.
            tile.toggleAttribute(MARK, Boolean(title && META_AI_ICON.test(title.textContent)));
        }
    }

    function scan(node) {
        // A whole start screen, a tile added to it, or an icon drawn late.
        const element = node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement;
        if (!element) {
            return;
        }
        const group = element.closest(TILE_GROUP);
        if (group) {
            markTiles(group);
        } else if (element === node) {
            node.querySelectorAll(TILE_GROUP).forEach(markTiles);
        }
    }

    const observer = new MutationObserver((records) => {
        for (const record of records) {
            if (record.type === "characterData") {
                // An icon title filled in later; text can never hold a tile
                // group, so only its ancestors are checked.
                scan(record.target);
            } else {
                record.addedNodes.forEach(scan);
            }
        }
    });

    window.__zapzapHideMetaAi = {
        setEnabled(on) {
            sheet.replaceSync(on ? RULES : "");
            if (on) {
                observer.observe(document, {childList: true, subtree: true, characterData: true});
                document.querySelectorAll(TILE_GROUP).forEach(markTiles);
            } else {
                // Nothing is hidden while off, so stop watching the page.
                observer.disconnect();
            }
        },
    };
    window.__zapzapHideMetaAi.setEnabled(true);
})();
