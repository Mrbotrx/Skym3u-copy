"use strict";

const fs = require("node:fs");
const path = require("node:path");
const https = require("node:https");
const http = require("node:http");
const { URL } = require("node:url");

// ==========================================
// KBCT IPTV V5 CONFIGURATION
// ==========================================

const CONFIG = {
    NAME: "KBCT IPTV V5",
    VERSION: "5.0.0",

    SOURCE: "https://go.skym3u.dev/fgs3fc.m3u?s=85f2",

    // Add only authorized alternative playlist sources.
    FALLBACK_SOURCES: [],

    OUTPUT: "Copy/kbct.m3u",
    BACKUP: "Copy/kbct-backup.m3u",

    TIMEOUT: 25000,
    RETRIES: 3,
    RETRY_DELAY: 2500,

    MAX_SIZE: 50 * 1024 * 1024,

    USER_AGENT:
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
};

// ==========================================
// LOGGER
// ==========================================

function log(message) {
    console.log(
        `[${new Date().toISOString()}] [KBCT] ${message}`
    );
}

function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// ==========================================
// HTTP FETCH
// ==========================================

function request(url, redirects = 0) {

    return new Promise((resolve, reject) => {

        if (redirects > 5) {
            return reject(new Error("Too many redirects"));
        }

        let parsed;

        try {
            parsed = new URL(url);
        } catch {
            return reject(new Error("Invalid URL"));
        }

        const client =
            parsed.protocol === "https:"
                ? https
                : http;

        const req = client.get(parsed, {
            headers: {
                "User-Agent": CONFIG.USER_AGENT,
                "Accept": "application/x-mpegURL, application/vnd.apple.mpegurl, text/plain, */*",
                "Cache-Control": "no-cache"
            },
            timeout: CONFIG.TIMEOUT
        }, response => {

            const status = response.statusCode || 0;

            if (
                [301, 302, 303, 307, 308].includes(status)
            ) {

                const location = response.headers.location;

                response.resume();

                if (!location) {
                    return reject(
                        new Error("Redirect location missing")
                    );
                }

                return resolve(
                    request(
                        new URL(location, parsed).toString(),
                        redirects + 1
                    )
                );
            }

            if (status !== 200) {

                response.resume();

                return reject(
                    new Error(`HTTP ${status}`)
                );
            }

            const chunks = [];
            let size = 0;

            response.on("data", chunk => {

                size += chunk.length;

                if (size > CONFIG.MAX_SIZE) {

                    req.destroy(
                        new Error("Playlist exceeds maximum size")
                    );

                    return;
                }

                chunks.push(chunk);
            });

            response.on("end", () => {

                resolve(
                    Buffer.concat(chunks).toString("utf8")
                );

            });

            response.on("error", reject);

        });

        req.on("timeout", () => {
            req.destroy(new Error("Request timeout"));
        });

        req.on("error", reject);

    });
}

// ==========================================
// RETRY SYSTEM
// ==========================================

async function fetchWithRetry(url) {

    let lastError;

    for (
        let attempt = 1;
        attempt <= CONFIG.RETRIES;
        attempt++
    ) {

        try {

            log(`Fetching: ${url}`);
            log(`Attempt ${attempt}/${CONFIG.RETRIES}`);

            const content = await request(url);

            if (!content.trim().startsWith("#EXTM3U")) {
                throw new Error("Invalid M3U header");
            }

            log("Source downloaded successfully.");

            return content;

        } catch (error) {

            lastError = error;

            log(`Fetch failed: ${error.message}`);

            if (attempt < CONFIG.RETRIES) {

                await sleep(
                    CONFIG.RETRY_DELAY * attempt
                );

            }
        }
    }

    throw lastError;
}

// ==========================================
// PLAYLIST PARSER
// ==========================================

function parseM3U(content) {

    const lines = content
        .replace(/^\uFEFF/, "")
        .split(/\r?\n/)
        .map(line => line.trim());

    if (!lines[0] || !lines[0].startsWith("#EXTM3U")) {
        throw new Error("M3U header missing");
    }

    const header = lines[0];
    const entries = [];

    let current = [];

    for (let i = 1; i < lines.length; i++) {

        const line = lines[i];

        if (!line) continue;

        if (line.startsWith("#EXTINF:")) {

            if (current.length) {
                entries.push(current);
            }

            current = [line];

        } else if (current.length) {

            current.push(line);

        }
    }

    if (current.length) {
        entries.push(current);
    }

    return {
        header,
        entries
    };
}

// ==========================================
// DUPLICATE REMOVAL
// ==========================================

function removeDuplicates(entries) {

    const seen = new Set();
    const result = [];

    let duplicates = 0;

    for (const entry of entries) {

        const stream = entry.find(line =>
            /^https?:\/\//i.test(line)
        );

        if (!stream) continue;

        let key;

        try {

            const parsed = new URL(stream);

            parsed.hash = "";

            key = parsed.toString();

        } catch {

            key = stream;

        }

        if (seen.has(key)) {

            duplicates++;
            continue;

        }

        seen.add(key);

        result.push(entry);
    }

    return {
        entries: result,
        duplicates
    };
}

// ==========================================
// PLAYLIST VALIDATION
// ==========================================

function validatePlaylist(entries) {

    if (!entries.length) {
        throw new Error("No channels found");
    }

    const valid = entries.filter(entry => {

        const hasInfo = entry.some(line =>
            line.startsWith("#EXTINF:")
        );

        const hasURL = entry.some(line =>
            /^https?:\/\//i.test(line)
        );

        return hasInfo && hasURL;

    });

    if (!valid.length) {
        throw new Error("No valid channels found");
    }

    return valid;
}

// ==========================================
// SAFE FILE SAVE
// ==========================================

function savePlaylist(content) {

    const output = path.resolve(CONFIG.OUTPUT);
    const backup = path.resolve(CONFIG.BACKUP);

    fs.mkdirSync(path.dirname(output), {
        recursive: true
    });

    const temporary = output + ".tmp";

    fs.writeFileSync(
        temporary,
        content,
        "utf8"
    );

    if (fs.existsSync(output)) {

        fs.copyFileSync(
            output,
            backup
        );

    }

    fs.renameSync(
        temporary,
        output
    );

    log(`Saved: ${CONFIG.OUTPUT}`);
}

// ==========================================
// GENERATOR
// ==========================================

async function generate(source) {

    const content = await fetchWithRetry(source);

    const parsed = parseM3U(content);

    const filtered = validatePlaylist(
        parsed.entries
    );

    const unique = removeDuplicates(filtered);

    const finalPlaylist = [
        parsed.header,
        ...unique.entries.flat()
    ].join("\n") + "\n";

    // Validate final output before replacing old playlist.
    const verification = parseM3U(finalPlaylist);

    validatePlaylist(verification.entries);

    savePlaylist(finalPlaylist);

    log("--------------------------------");
    log(`Original channels: ${parsed.entries.length}`);
    log(`Valid channels: ${filtered.length}`);
    log(`Unique channels: ${unique.entries.length}`);
    log(`Duplicates removed: ${unique.duplicates}`);
    log("--------------------------------");

}

// ==========================================
// MAIN
// ==========================================

async function main() {

    log(`${CONFIG.NAME} v${CONFIG.VERSION}`);
    log("Generator started.");

    const sources = [
        CONFIG.SOURCE,
        ...CONFIG.FALLBACK_SOURCES
    ];

    let lastError;

    for (const source of sources) {

        try {

            await generate(source);

            log("GENERATION COMPLETED SUCCESSFULLY");

            return;

        } catch (error) {

            lastError = error;

            log(`Source failed: ${error.message}`);
        }
    }

    log("All configured sources failed.");

    throw lastError || new Error("No sources available");
}

// ==========================================
// EXECUTION
// ==========================================

main().catch(error => {

    console.error("FATAL ERROR:", error.message);

    process.exitCode = 1;

});
