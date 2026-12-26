/* Hand a video that this Qt WebEngine build cannot decode to ZapZap.
 *
 * WhatsApp videos are H.264/AAC. Qt WebEngine builds without proprietary
 * codecs (the PyQt6 wheels, used on Windows) fail them with
 * MEDIA_ERR_SRC_NOT_SUPPORTED. This script only reacts to that failure, so it
 * does nothing where the engine can play the video. It reads the video from
 * WhatsApp's own origin and sends it only to the ZapZap bridge.
 */
(() => {
    "use strict";

    if (window.__zapzapVideoFallback) return;

    // A video on a slow connection can take a while to fail after the click.
    const GESTURE_WINDOW_MS = 120000;
    const PIECE_BYTES = 768 * 1024;
    const SIZE_BADGE = /^\s*\d+([.,]\d+)?\s*[kMG]?B\s*$/i;

    const failed = new Map(); // short message id -> stream URL
    let lastGesture = -Infinity;
    let lastMessage = null;
    let sequence = 0;
    let active = null;        // {token, id}

    // The page uses either the full message id or only its last part.
    const shortId = (id) => (id && (id.split("_")[2] || id)) || null;
    const messageOf = (node) => {
        const row = node.closest("[data-id]");
        return row ? shortId(row.getAttribute("data-id")) : null;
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
    const send = async (bridge, token, url) => {
        let offset = 0;
        let total = Infinity;
        while (offset < total) {
            const response = await fetch(url, {headers: {Range: `bytes=${offset}-`}});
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

    const open = async ({url, id}) => {
        const bridge = window._zapZapBridge;
        if (!bridge || !bridge.begin_video || (active && active.id === id)) return;
        const token = `video-${++sequence}`;
        const mine = active = {token, id};
        try {
            if (await call(bridge, "begin_video", token) &&
                await send(bridge, token, url)) {
                bridge.end_video(token);
            }
        } catch (error) {
            console.warn("[ZapZap video]", error && error.message);
            bridge.fail_video(token);
        } finally {
            if (active === mine) active = null;
        }
    };

    const isSizeBadge = (target) => {
        const row = target.closest("[data-id]");
        for (let node = target; node && node !== row; node = node.parentElement) {
            if (SIZE_BADGE.test(node.textContent)) return true;
        }
        return false;
    };

    document.addEventListener("click", (event) => {
        if (!event.isTrusted || !(event.target instanceof Element)) return;
        lastGesture = performance.now();
        lastMessage = messageOf(event.target);
        // After a failure WhatsApp replaces the play button with the size of
        // the video, and clicking that does nothing.
        const url = failed.get(lastMessage);
        if (url && isSizeBadge(event.target)) open({url, id: lastMessage});
    }, true);

    document.addEventListener("keydown", (event) => {
        if (!event.isTrusted || (event.key !== "Enter" && event.key !== " ")) return;
        lastGesture = performance.now();
        lastMessage = event.target instanceof Element ? messageOf(event.target) : null;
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
        if (!stream) return;
        failed.set(stream.id, stream.url);
        if (wasRequested(video, stream.id)) open(stream);
    }, true);

    window.__zapzapVideoFallback = {isActive: () => active !== null};
})();
