// Finds WhatsApp Web's own navigation column (Chats, Calls, Status...) so that
// ZapZap's Qt sidebar can show those destinations instead. The native column is
// hidden only while every required destination was recognised, nothing in it
// is unknown and ZapZap is listening on the bridge; otherwise it stays as it
// is. The state sent to Python holds destination IDs, booleans and badge
// numbers only: never text from the page.
(() => {
    const previous = window._zapZapNativeNavigation;
    if (previous) {
        previous.setEnabled(true);
        return;
    }

    const HIDDEN_ATTRIBUTE = "data-zapzap-native-nav";
    const STYLE_ID = "zapzap-native-navigation-style";
    const CHECK_INTERVAL_MS = 2000;

    // [id, data-icon pattern, English aria-label pattern]. Icon names are
    // the same in every language; labels are a fallback for English only.
    const DESTINATIONS = [
        ["settings", /(^|-)(settings|cog|gear)(-|$)/, /^settings$/i],
        ["status", /(^|-)status(-|$)/, /^status$/i],
        ["channels", /newsletter|(^|-)channels?(-|$)/, /^channels$/i],
        ["communities", /communit/, /^communities$/i],
        ["calls", /(^|-)(calls?|phone)(-|$)/, /^calls$/i],
        ["meta_ai", /meta-?ai|(^|-)ai(-|$)/, /meta ai/i],
        ["media", /(^|-)(media|gallery)(-|$)/, /^media$/i],
        ["chats", /(^|-)chats?(-|$)/, /^chats$/i],
        ["profile", /(^|-)(default-user|person|profile|avatar)(-|$)/, /^profile$/i],
    ];
    const REQUIRED = {required};
    const ITEM_SELECTOR = '[data-navbar-item], button, [role="button"], [role="tab"]';
    const ACTIVE_SELECTOR = '[aria-pressed="true"], [aria-selected="true"], ' +
        '[aria-current]:not([aria-current="false"]), [data-navbar-item-selected="true"]';

    const isRailBox = (node) => {
        const bounds = node.getBoundingClientRect();
        return (
            bounds.left <= 24 &&
            bounds.width >= 40 &&
            bounds.width <= 120 &&
            bounds.height >= window.innerHeight * 0.5 &&
            getComputedStyle(node).visibility !== "hidden"
        );
    };

    const commonAncestor = (nodes) => {
        let ancestor = nodes[0];
        while (ancestor && !nodes.every((node) => ancestor.contains(node))) {
            ancestor = ancestor.parentElement;
        }
        return ancestor;
    };

    const controller = {
        enabled: {enabled},
        bridge: null,
        rail: null,
        items: {},
        observer: null,
        timer: null,
        framePending: false,
        lastReport: "",

        boot() {
            window._zapZapNativeNavigation = this;
            window.addEventListener("zapzap-bridge-ready", () => this.schedule());
            this.timer = setInterval(() => this.check(), CHECK_INTERVAL_MS);
            this.schedule();
        },

        setEnabled(enabled) {
            this.enabled = Boolean(enabled);
            if (!this.enabled) {
                this.release();
            }
            this.schedule();
        },

        release() {
            if (this.observer) {
                this.observer.disconnect();
                this.observer = null;
            }
            if (this.rail) {
                this.rail.removeAttribute(HIDDEN_ATTRIBUTE);
            }
            this.rail = null;
            this.items = {};
        },

        ensureStyle() {
            if (document.getElementById(STYLE_ID) || !document.head) {
                return;
            }
            const style = document.createElement("style");
            style.id = STYLE_ID;
            style.textContent = `[${HIDDEN_ATTRIBUTE}="hidden"] { display: none !important; }`;
            document.head.appendChild(style);
        },

        check() {
            if (!this.enabled) {
                return;
            }
            // Cheap while the rail is alive; the observer reports changes.
            if (!this.rail || !this.rail.isConnected || !this.bridgeReady()) {
                this.schedule();
            }
        },

        schedule() {
            if (this.framePending) {
                return;
            }
            this.framePending = true;
            requestAnimationFrame(() => {
                this.framePending = false;
                this.update();
            });
        },

        bridgeReady() {
            const bridge = window._zapZapBridge;
            this.bridge = bridge && typeof bridge.on_native_navigation_state === "function"
                ? bridge : null;
            return this.bridge !== null;
        },

        findRail() {
            if (this.rail && this.rail.isConnected) {
                return this.rail;
            }
            this.release();
            let rail = null;
            const marked = [...document.querySelectorAll("[data-navbar-item]")];
            if (marked.length >= 2) {
                rail = commonAncestor(marked);
            } else {
                const candidates = new Set(document.querySelectorAll(
                    'header, nav, [role="navigation"]'
                ));
                for (const action of document.querySelectorAll('button, [role="button"], [role="tab"]')) {
                    if (action.closest("#side, #main, [data-zapzap-component]")) {
                        continue;
                    }
                    candidates.add(action.parentElement);
                }
                for (const candidate of candidates) {
                    if (candidate && isRailBox(candidate)) {
                        rail = candidate;
                        break;
                    }
                }
            }
            // Widen to the whole column, so the bottom group (settings,
            // profile) is part of what is scanned and hidden.
            while (rail && rail.parentElement && rail.parentElement !== document.body &&
                isRailBox(rail.parentElement)) {
                rail = rail.parentElement;
            }
            if (!rail || !isRailBox(rail) || rail.contains(document.getElementById("side"))) {
                return null;
            }
            this.rail = rail;
            this.observer = new MutationObserver(() => this.schedule());
            this.observer.observe(rail, {
                childList: true,
                subtree: true,
                characterData: true,
                attributes: true,
                attributeFilter: ["aria-pressed", "aria-selected", "aria-current",
                    "data-navbar-item-selected", "data-icon"],
            });
            return rail;
        },

        identify(item) {
            const icons = [item, ...item.querySelectorAll("[data-icon]")]
                .map((node) => node.getAttribute("data-icon") || "")
                .filter(Boolean);
            const label = item.getAttribute("aria-label") || "";
            for (const [id, iconPattern, labelPattern] of DESTINATIONS) {
                if (icons.some((icon) => iconPattern.test(icon)) || labelPattern.test(label)) {
                    return id;
                }
            }
            if (item.querySelector("img")) {
                return "profile";
            }
            return null;
        },

        scan(rail) {
            // Measure with the column shown. Nothing paints inside this
            // synchronous block, so restoring the attribute never flickers.
            const wasHidden = rail.getAttribute(HIDDEN_ATTRIBUTE) === "hidden";
            if (wasHidden) {
                rail.removeAttribute(HIDDEN_ATTRIBUTE);
            }
            const items = {};
            const counts = {};
            let unknown = 0;
            let active = null;
            try {
                const candidates = [...rail.querySelectorAll(ITEM_SELECTOR)].filter((node) =>
                    !node.closest("[data-zapzap-component]") && node.getClientRects().length > 0);
                // Keep the outermost interactive element of each item.
                const outer = candidates.filter((node) =>
                    !candidates.some((other) => other !== node && other.contains(node)));
                for (const item of outer) {
                    const id = this.identify(item);
                    if (!id || items[id]) {
                        unknown += 1;
                        continue;
                    }
                    items[id] = item;
                    const digits = /\d+/.exec(item.textContent || "");
                    counts[id] = digits ? Math.min(Number(digits[0]), 9999) : 0;
                    if (item.matches(ACTIVE_SELECTOR) || item.querySelector(ACTIVE_SELECTOR)) {
                        active = active || id;
                    }
                }
            } finally {
                if (wasHidden) {
                    rail.setAttribute(HIDDEN_ATTRIBUTE, "hidden");
                }
            }
            return { items, counts, unknown, active };
        },

        update() {
            try {
                const bridgeReady = this.bridgeReady();
                const rail = this.enabled ? this.findRail() : null;
                const result = rail ? this.scan(rail) : { items: {}, counts: {}, unknown: 0, active: null };
                this.items = result.items;
                const found = Object.keys(result.items);
                const complete = REQUIRED.every((id) => found.includes(id));
                const available = Boolean(rail) && bridgeReady && complete && result.unknown === 0;
                if (rail) {
                    this.ensureStyle();
                    if (available) {
                        rail.setAttribute(HIDDEN_ATTRIBUTE, "hidden");
                    } else {
                        rail.removeAttribute(HIDDEN_ATTRIBUTE);
                    }
                }
                this.report({
                    enabled: this.enabled,
                    available,
                    rail: Boolean(rail),
                    found,
                    unknown: result.unknown,
                    active: result.active,
                    counts: result.counts,
                });
            } catch (_) {
                // Never leave WhatsApp without its navigation after an error.
                if (this.rail) {
                    this.rail.removeAttribute(HIDDEN_ATTRIBUTE);
                }
                this.report({ enabled: this.enabled, available: false, rail: false,
                    found: [], unknown: 0, active: null, counts: {} });
            }
        },

        report(state) {
            this.lastState = state;
            const payload = JSON.stringify(state);
            if (payload === this.lastReport || !this.bridge) {
                return;
            }
            this.lastReport = payload;
            try {
                this.bridge.on_native_navigation_state(payload);
            } catch (_) {
                // The integration is optional.
            }
        },

        // For tools/whatsapp_smoke.py: what was recognised, without hiding
        // anything or reporting to ZapZap.
        probe() {
            const rail = this.findRail();
            if (!rail) {
                return { rail: false, found: [], unknown: 0 };
            }
            const result = this.scan(rail);
            return { rail: true, found: Object.keys(result.items), unknown: result.unknown };
        },

        open(id) {
            const item = this.items[id];
            if (!item || !item.isConnected) {
                this.schedule();
                return false;
            }
            item.click();
            this.schedule();
            return true;
        },
    };

    controller.boot();
})();
