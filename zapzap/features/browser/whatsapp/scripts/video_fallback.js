/* Hand a video that this Qt WebEngine build cannot decode to ZapZap.
 *
 * WhatsApp videos are H.264/AAC. Qt WebEngine builds without proprietary
 * codecs (the PyQt6 wheels, used on Windows) cannot play them. WhatsApp also
 * tests videos it downloads in the background, and once a test fails it no
 * longer tries to play that message. So a click on a video in a chat goes
 * straight to ZapZap, and a video opened elsewhere is taken over when it
 * fails. Nothing is installed where the engine can play the video. The video
 * is read from WhatsApp's own origin and sent only to the ZapZap bridge.
 */
(() => {
    "use strict";

    if (window.__zapzapVideoFallback) return;
    if (document.createElement("video")
            .canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"')) return;

    // A video on a slow connection can take a while to fail after the click.
    const GESTURE_WINDOW_MS = 120000;
    const PIECE_BYTES = 768 * 1024;
    // Videos WhatsApp removed from its servers never answer.
    const RESPONSE_TIMEOUT_MS = 45000;
    const DOUBLE_CLICK_MS = 1000;
    const VIDEO = '[data-testid="video-content"]';
    // States in which WhatsApp must first ask the phone for the file. Not
    // NEED_POKE: a video that failed the background test ends up there too.
    const UNAVAILABLE = ["ERROR_MISSING", "REUPLOADING"];
    // In these the button over the picture is the size label, which only starts
    // another useless download. In others it is picture in picture or cancel.
    const SIZE_LABEL = ["NEED_POKE", "ERROR_UNSUPPORTED"];
    // The next click on these goes to WhatsApp, which can ask the phone.
    const unanswered = new Set();

    let lastGesture = -Infinity;
    let lastMessage = null;
    let sequence = 0;
    let active = null;        // {token, id, started, abort}

    // The page uses either the full message id or only its last part.
    const shortId = (id) => (id && (id.split("_")[2] || id)) || null;
    const messageOf = (node) => {
        const row = node.closest("[data-id]");
        return row ? shortId(row.getAttribute("data-id")) : null;
    };

    // The row only has part of the id; the component has the whole message.
    const modelOf = (node) => {
        const key = Object.keys(node).find((name) => name.startsWith("__reactFiber$"));
        let fiber = key ? node[key] : null;
        for (let depth = 0; fiber && depth < 60; depth++, fiber = fiber.return) {
            const msg = fiber.memoizedProps && fiber.memoizedProps.msg;
            if (msg && msg.id) return msg;
        }
        return null;
    };

    const chatVideo = (target) => {
        const node = target.closest(VIDEO);
        if (!node) return null;
        const row = node.closest("[data-id]");
        // Clicks select messages while there are checkboxes.
        if (row && row.querySelector('[role="checkbox"], input[type="checkbox"]')) return null;
        const msg = modelOf(node);
        if (!msg || msg.type !== "video" || msg.isGif || msg.isViewOnce) return null;
        if (msg.id.fromMe && !(msg.ack > 0)) return null;  // still being sent
        const stage = msg.mediaData && msg.mediaData.mediaStage;
        if (UNAVAILABLE.includes(stage)) return null;
        if (target.closest("button") && !SIZE_LABEL.includes(stage)) return null;
        const key = String(msg.id);
        if (unanswered.delete(shortId(key))) return null;
        return {url: new URL(`/stream/video?key=${key}`, location.href).href, id: shortId(key)};
    };

    const streamOf = (source) => {
        try {
            const url = new URL(source, location.href);
            if (url.origin !== location.origin ||
                !url.pathname.startsWith("/stream/video")) return null;
            return {url: url.href, id: shortId(url.searchParams.get("key")) || url.href};
        } catch (_) {
            return null;
        }
    };

    const call = (bridge, method, ...args) =>
        new Promise((resolve) => bridge[method](...args, resolve));

    const toBase64 = (blob) => new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.slice(reader.result.indexOf(",") + 1));
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(blob);
    });

    // WhatsApp answers with one range at a time, so ask until it is complete.
    const send = async (bridge, token, url, abort) => {
        let offset = 0;
        let total = Infinity;
        while (offset < total) {
            const timeout = setTimeout(() => abort.abort(), RESPONSE_TIMEOUT_MS);
            const response = await fetch(url, {
                headers: {Range: `bytes=${offset}-`}, signal: abort.signal,
            }).finally(() => clearTimeout(timeout));
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const blob = await response.blob();
            if (response.status === 206) {
                const range = /bytes (\d+)-\d+\/(\d+)/.exec(
                    response.headers.get("Content-Range") || ""
                );
                if (!range || Number(range[1]) !== offset) throw new Error("bad range");
                total = Number(range[2]);
            } else {
                if (offset) throw new Error("range ignored");
                total = blob.size;
            }
            if (!blob.size) throw new Error("empty response");
            for (let start = 0; start < blob.size; start += PIECE_BYTES) {
                const piece = blob.slice(start, start + PIECE_BYTES);
                // Waiting for the answer keeps one piece in flight and lets
                // ZapZap stop the transfer when the player is closed.
                if (!await call(bridge, "video_piece", token, offset, total,
                                await toBase64(piece))) return false;
                offset += piece.size;
            }
        }
        return true;
    };

    const ready = () => Boolean(window._zapZapBridge && window._zapZapBridge.begin_video);

    const open = async ({url, id}) => {
        const started = performance.now();
        if (active) {
            if (active.id === id && started - active.started < DOUBLE_CLICK_MS) return;
            active.abort.abort();
        }
        const bridge = window._zapZapBridge;
        const token = `video-${++sequence}`;
        const mine = active = {token, id, started, abort: new AbortController()};
        try {
            if (await call(bridge, "begin_video", token) &&
                await send(bridge, token, url, mine.abort)) {
                bridge.end_video(token);
            }
        } catch (error) {
            console.warn("[ZapZap video]", error && error.message);
            if (active === mine) unanswered.add(id);
            bridge.fail_video(token);
        } finally {
            if (active === mine) active = null;
        }
    };

    const onGesture = (event) => {
        if (!event.isTrusted || !(event.target instanceof Element)) return;
        lastGesture = performance.now();
        lastMessage = messageOf(event.target);
        const video = ready() ? chatVideo(event.target) : null;
        if (!video) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        open(video);
    };
    document.addEventListener("click", onGesture, true);
    document.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") onGesture(event);
    }, true);

    // Only what the user opened: not GIFs that play by themselves in a chat.
    const wasRequested = (video, id) => {
        if (performance.now() - lastGesture > GESTURE_WINDOW_MS) return false;
        if (lastMessage === id) return true;
        return !video.loop && !video.closest("[data-id]");
    };

    document.addEventListener("error", (event) => {
        const video = event.target;
        if (!(video instanceof HTMLVideoElement) || !video.error ||
            video.error.code !== MediaError.MEDIA_ERR_SRC_NOT_SUPPORTED) return;
        const stream = streamOf(video.currentSrc || video.src);
        if (!stream || !ready() || !wasRequested(video, stream.id)) return;
        // WhatsApp would mark the message as failed and not play it again.
        event.stopImmediatePropagation();
        open(stream);
    }, true);

    window.__zapzapVideoFallback = {isActive: () => active !== null};
})();
