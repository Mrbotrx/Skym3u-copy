"use strict";

const fs = require("node:fs");
const path = require("node:path");

const CONFIG = {
APP_NAME: "KBCT IPTV V5",

SOURCE_URL:
    process.env.SOURCE_URL ||
    "https://go.skym3u.dev/fgs3fc.m3u?s=85f2",

FALLBACK_SOURCES: (
    process.env.FALLBACK_SOURCE_URLS || ""
).split(",").map(x => x.trim()).filter(Boolean),

OUTPUT_FILE: path.join("Copy", "kbct.m3u"),

TIMEOUT: 25000,
MAX_RETRIES: 3,
RETRY_DELAY: 2500,

USER_AGENT:
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",

MAX_SIZE: 50 * 1024 * 1024

};

const sleep = ms =>
new Promise(resolve => setTimeout(resolve, ms));

function log(message) {
console.log("[${CONFIG.APP_NAME}] ${message}");
}

function normalizeURL(url) {
try {
const parsed = new URL(url.trim());

    parsed.hash = "";

    return parsed.toString();
} catch {
    return url.trim();
}

}

async function fetchSource(url) {

for (let attempt = 1; attempt <= CONFIG.MAX_RETRIES; attempt++) {

    const controller = new AbortController();

    const timer = setTimeout(
        () => controller.abort(),
        CONFIG.TIMEOUT
    );

    try {

        log(`Fetching source: ${url}`);
        log(`Attempt ${attempt}/${CONFIG.MAX_RETRIES}`);

        const response = await fetch(url, {
            method: "GET",
            redirect: "follow",

            headers: {
                "User-Agent": CONFIG.USER_AGENT,
                "Accept": "application/x-mpegURL, application/vnd.apple.mpegurl, text/plain, */*",
                "Cache-Control": "no-cache"
            },

            signal: controller.signal
        });

        if (!response.ok) {

            const status = response.status;

            if (
                status === 403 ||
                status === 401 ||
                status === 404
            ) {
                throw new Error(
                    `Source rejected request: HTTP ${status}`
                );
            }

            if (
                status === 429 ||
                status === 408 ||
                status >= 500
            ) {
                throw new Error(
                    `Temporary HTTP error: ${status}`
                );
            }

            throw new Error(`HTTP ${status}`);
        }

        const declaredSize = Number(
            response.headers.get("content-length") || 0
        );

        if (declaredSize > CONFIG.MAX_SIZE) {
            throw new Error("Source exceeds maximum allowed size.");
        }

        const buffer = Buffer.from(
            await response.arrayBuffer()
        );

        if (buffer.length > CONFIG.MAX_SIZE) {
            throw new Error("Downloaded playlist is too large.");
        }

        const content = buffer.toString("utf8")
            .replace(/^\uFEFF/, "")
            .trim();

        if (!content.startsWith("#EXTM3U")) {
            throw new Error(
                "Invalid playlist: M3U header missing."
            );
        }

        log(`Downloaded ${buffer.length} bytes successfully.`);

        return content;

    } catch (error) {

        log(`Fetch error: ${error.message}`);

        if (attempt === CONFIG.MAX_RETRIES) {
            throw error;
        }

        await sleep(
            CONFIG.RETRY_DELAY * attempt
        );

    } finally {

        clearTimeout(timer);

    }
}

throw new Error("All fetch attempts failed.");

}

function parsePlaylist(content) {

const lines = content
    .split(/\r?\n/)
    .map(line => line.trim())
    .filter(Boolean);

if (!lines[0].startsWith("#EXTM3U")) {
    throw new Error("Invalid M3U playlist.");
}

const header = [];
const entries = [];

let currentEntry = [];

for (const line of lines) {

    if (line.startsWith("#EXTINF:")) {

        if (currentEntry.length) {
            entries.push(currentEntry);
        }

        currentEntry = [line];

    } else if (currentEntry.length) {

        currentEntry.push(line);

    } else {

        header.push(line);

    }
}

if (currentEntry.length) {
    entries.push(currentEntry);
}

return {
    header,
    entries
};

}

function removeDuplicates(playlist) {

const seen = new Set();
const uniqueEntries = [];

let duplicates = 0;

for (const entry of playlist.entries) {

    const streamURL = entry.find(line =>
        /^https?:\/\//i.test(line)
    );

    if (!streamURL) {
        uniqueEntries.push(entry);
        continue;
    }

    const key = normalizeURL(streamURL);

    if (seen.has(key)) {

        duplicates++;
        continue;

    }

    seen.add(key);

    uniqueEntries.push(entry);
}

return {
    header: playlist.header,
    entries: uniqueEntries,
    duplicates
};

}

function buildPlaylist(playlist) {

const output = [
    ...playlist.header,
    ...playlist.entries.flat()
];

return output.join("\n") + "\n";

}

function validatePlaylist(content) {

const playlist = parsePlaylist(content);

if (!playlist.entries.length) {
    throw new Error("Playlist contains no channel entries.");
}

const validEntries = playlist.entries.filter(entry =>
    entry.some(line => /^https?:\/\//i.test(line))
);

if (!validEntries.length) {
    throw new Error("No valid HTTP/HTTPS stream URLs found.");
}

return playlist;

}

async function savePlaylist(content) {

const output = CONFIG.OUTPUT_FILE;

const directory = path.dirname(output);

fs.mkdirSync(directory, {
    recursive: true
});

const temporaryFile = output + ".tmp";

fs.writeFileSync(
    temporaryFile,
    content,
    "utf8"
);

fs.renameSync(
    temporaryFile,
    output
);

log(`Playlist saved: ${output}`);

}

async function processSource(url) {

const content = await fetchSource(url);

const parsed = validatePlaylist(content);

const result = removeDuplicates(parsed);

const finalContent = buildPlaylist(result);

validatePlaylist(finalContent);

await savePlaylist(finalContent);

log("--------------------------------");
log(`Total channels: ${parsed.entries.length}`);
log(`Unique channels: ${result.entries.length}`);
log(`Duplicates removed: ${result.duplicates}`);
log(`Output: ${CONFIG.OUTPUT_FILE}`);
log("--------------------------------");

return true;

}

async function main() {

log("Starting IPTV Generator...");

const sources = [
    CONFIG.SOURCE_URL,
    ...CONFIG.FALLBACK_SOURCES
];

let lastError;

for (let i = 0; i < sources.length; i++) {

    const source = sources[i];

    try {

        log(`Source ${i + 1}/${sources.length}`);

        await processSource(source);

        log("GENERATION SUCCESSFUL");

        return;

    } catch (error) {

        lastError = error;

        log(`Source failed: ${error.message}`);

        if (i < sources.length - 1) {
            log("Trying next configured source...");
        }
    }
}

log("ALL SOURCES FAILED.");

if (fs.existsSync(CONFIG.OUTPUT_FILE)) {
    log("Previous playlist preserved.");
}

throw lastError || new Error("No source available.");

}

main().catch(error => {

console.error("\nGENERATOR FAILED:");
console.error(error);

process.exitCode = 1;

});
