"use strict";

const CONFIG = Object.freeze({

    APP: "KBCT IPTV GENERATOR",

    VERSION: "3.0.0",

    SOURCE:
        "https://go.skym3u.dev/fgs3fc.m3u?s=85f2",

    OUTPUT:
        "Copy/kbct.m3u",

    BRANCH: "main",

    TIMEOUT: 60000,

    RETRIES: 4,

    RETRY_DELAY: 3000,

    USER_AGENT:
        "KBCT-IPTV-Generator/3.0",

    MIN_CHANNELS: 1,

    REMOVE_KEYWORDS: [
        "promo",
        "promotion",
        "advertisement",
        "advertising",
        "skym3u",
        "sky m3u",
        "subscribe now",
        "join telegram",
        "telegram promo"
    ]

});

const API = "https://api.github.com";

const sleep = ms =>
    new Promise(resolve => setTimeout(resolve, ms));

function log(type, message) {

    console.log(
        `[${new Date().toISOString()}] [${type}] ${message}`
    );

}

function env(name, fallback = "") {

    return process.env[name] || fallback;

}

function requiredEnv(name) {

    const value = env(name);

    if (!value) {
        throw new Error(`Missing environment variable: ${name}`);
    }

    return value;

}

// ======================================
// HTTP ENGINE
// ======================================

async function httpRequest(
    url,
    options = {},
    redirects = 0
) {

    const controller = new AbortController();

    const timeout = setTimeout(
        () => controller.abort(),
        CONFIG.TIMEOUT
    );

    try {

        const response = await fetch(url, {

            ...options,

            signal: controller.signal,

            redirect: "manual",

            headers: {

                "User-Agent": CONFIG.USER_AGENT,

                "Accept": "*/*",

                ...options.headers

            }

        });

        if (
            response.status >= 300 &&
            response.status < 400
        ) {

            const location =
                response.headers.get("location");

            if (!location) {
                throw new Error("Invalid redirect");
            }

            if (redirects >= 8) {
                throw new Error("Too many redirects");
            }

            const nextURL = new URL(
                location,
                url
            ).href;

            return await httpRequest(
                nextURL,
                options,
                redirects + 1
            );

        }

        return response;

    } finally {

        clearTimeout(timeout);

    }

}

// ======================================
// SOURCE ENGINE
// ======================================

async function downloadPlaylist() {

    const source = env(
        "SOURCE_URL",
        CONFIG.SOURCE
    );

    const headers = {

        "User-Agent":
            env("SOURCE_USER_AGENT", CONFIG.USER_AGENT),

        "Accept":
            "application/vnd.apple.mpegurl, application/x-mpegURL, */*",

        "Accept-Language":
            "en-US,en;q=0.9"

    };

    // Optional provider-authorized headers.

    if (env("SOURCE_REFERER")) {

        headers["Referer"] =
            env("SOURCE_REFERER");

    }

    if (env("SOURCE_AUTHORIZATION")) {

        headers["Authorization"] =
            env("SOURCE_AUTHORIZATION");

    }

    for (
        let attempt = 1;
        attempt <= CONFIG.RETRIES;
        attempt++
    ) {

        try {

            log(
                "SOURCE",
                `Download attempt ${attempt}/${CONFIG.RETRIES}`
            );

            const response = await httpRequest(
                source,
                {
                    method: "GET",
                    headers
                }
            );

            if (response.status === 403) {

                throw new Error(
                    "HTTP 403: Source server denied access. Check provider authorization or IP restrictions."
                );

            }

            if (!response.ok) {

                throw new Error(
                    `HTTP ${response.status}`
                );

            }

            const content = await response.text();

            if (!content || content.length < 10) {

                throw new Error(
                    "Empty playlist response"
                );

            }

            if (!content.includes("#EXTM3U")) {

                throw new Error(
                    "Invalid M3U response or HTML page received"
                );

            }

            log(
                "SOURCE",
                `Downloaded ${content.length} characters`
            );

            return content;

        } catch (error) {

            log(
                "WARNING",
                error.message
            );

            if (attempt === CONFIG.RETRIES) {

                throw new Error(
                    `Source download failed: ${error.message}`
                );

            }

            await sleep(
                CONFIG.RETRY_DELAY * attempt
            );

        }

    }

    throw new Error("Source unavailable");

}

// ======================================
// PLAYLIST PARSER
// ======================================

function parsePlaylist(content) {

    const lines = content
        .replace(/^\uFEFF/, "")
        .split(/\r?\n/)
        .map(line => line.trim());

    if (
        !lines.some(line =>
            line.startsWith("#EXTM3U")
        )
    ) {

        throw new Error("Invalid M3U header");

    }

    const entries = [];

    let current = [];

    for (const line of lines) {

        if (!line) continue;

        if (line.startsWith("#EXTM3U")) {
            continue;
        }

        if (line.startsWith("#EXTINF:")) {

            if (current.length) {

                entries.push(current);

            }

            current = [line];

            continue;

        }

        if (!current.length) continue;

        current.push(line);

        if (
            /^https?:\/\//i.test(line)
        ) {

            entries.push(current);

            current = [];

        }

    }

    if (current.length) {

        entries.push(current);

    }

    return entries;

}

// ======================================
// CHANNEL INFORMATION
// ======================================

function getChannelName(entry) {

    const line = entry.find(item =>
        item.startsWith("#EXTINF:")
    );

    if (!line) return "";

    const index = line.lastIndexOf(",");

    return index >= 0
        ? line.slice(index + 1).trim()
        : "";

}

function getGroup(entry) {

    const line = entry.find(item =>
        item.startsWith("#EXTINF:")
    );

    if (!line) return "";

    const match = line.match(
        /group-title="([^"]*)"/i
    );

    return match ? match[1].trim() : "";

}

function getStream(entry) {

    return entry.find(line =>
        /^https?:\/\//i.test(line)
    ) || "";

}

function normalize(value) {

    return value
        .toLowerCase()
        .replace(/[^a-z0-9]/g, "");

}

// ======================================
// PROMO FILTER
// ======================================

function isPromo(entry) {

    const metadata = entry
        .filter(line =>
            line.startsWith("#EXTINF:")
        )
        .join(" ")
        .toLowerCase();

    return CONFIG.REMOVE_KEYWORDS.some(
        keyword => metadata.includes(keyword)
    );

}

// ======================================
// DUPLICATE FILTER
// ======================================

function processPlaylist(entries) {

    const output = [];

    const seenStreams = new Set();

    const stats = {

        total: entries.length,

        final: 0,

        promo: 0,

        duplicate: 0,

        invalid: 0

    };

    for (const entry of entries) {

        const name = getChannelName(entry);

        const stream = getStream(entry);

        if (!name || !stream) {

            stats.invalid++;

            continue;

        }

        if (isPromo(entry)) {

            stats.promo++;

            continue;

        }

        let validURL;

        try {

            validURL = new URL(stream);

            if (
                !["http:", "https:"].includes(
                    validURL.protocol
                )
            ) {
                throw new Error("Invalid protocol");
            }

        } catch {

            stats.invalid++;

            continue;

        }

        // Exact stream duplicate removal.
        // Different streams with the same channel name
        // are retained.

        const streamKey = stream.trim();

        if (seenStreams.has(streamKey)) {

            stats.duplicate++;

            continue;

        }

        seenStreams.add(streamKey);

        output.push(entry);

    }

    stats.final = output.length;

    return {
        entries: output,
        stats
    };

}

// ======================================
// PLAYLIST BUILDER
// ======================================

function buildPlaylist(entries) {

    const result = ["#EXTM3U"];

    for (const entry of entries) {

        result.push(...entry);

    }

    return result.join("\n") + "\n";

}

// ======================================
// GITHUB API
// ======================================

async function githubAPI(url, options = {}) {

    const token = requiredEnv("GITHUB_TOKEN");

    return httpRequest(url, {

        ...options,

        headers: {

            "Authorization":
                `Bearer ${token}`,

            "Accept":
                "application/vnd.github+json",

            "X-GitHub-Api-Version":
                "2022-11-28",

            ...options.headers

        }

    });

}

// ======================================
// GITHUB UPLOAD
// ======================================

async function uploadPlaylist(content) {

    const repository = requiredEnv(
        "GITHUB_REPOSITORY"
    );

    const [owner, repo] =
        repository.split("/");

    if (!owner || !repo) {

        throw new Error(
            "Invalid GitHub repository"
        );

    }

    const filePath = CONFIG.OUTPUT
        .split("/")
        .map(encodeURIComponent)
        .join("/");

    const endpoint =
        `${API}/repos/${owner}/${repo}/contents/${filePath}`;

    log("GITHUB", "Checking existing playlist");

    const existing = await githubAPI(
        `${endpoint}?ref=${encodeURIComponent(CONFIG.BRANCH)}`
    );

    let sha = null;

    if (existing.status === 200) {

        const data = await existing.json();

        sha = data.sha;

        if (data.content && data.encoding === "base64") {

            const previous = Buffer
                .from(
                    data.content.replace(/\s/g, ""),
                    "base64"
                )
                .toString("utf8");

            if (previous === content) {

                log(
                    "GITHUB",
                    "Playlist unchanged. No upload required."
                );

                return;

            }

        }

    } else if (existing.status !== 404) {

        const errorText = await existing.text();

        throw new Error(
            `GitHub read error ${existing.status}: ${errorText}`
        );

    }

    const payload = {

        message: "KBCT IPTV Auto Update",

        content: Buffer
            .from(content, "utf8")
            .toString("base64"),

        branch: CONFIG.BRANCH

    };

    if (sha) {

        payload.sha = sha;

    }

    log("GITHUB", "Uploading playlist");

    const response = await githubAPI(
        endpoint,
        {

            method: "PUT",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(payload)

        }
    );

    const result = await response.json();

    if (!response.ok) {

        throw new Error(
            `GitHub upload failed: ${JSON.stringify(result)}`
        );

    }

    log(
        "GITHUB",
        `Upload successful: ${result.commit.sha}`
    );

}

// ======================================
// MAIN
// ======================================

async function main() {

    console.log(`
========================================
       KBCT IPTV GENERATOR V3
========================================
       ADVANCED JAVASCRIPT ENGINE
       NO PYTHON
       NO GIT CHECKOUT
       GITHUB REST API
========================================
`);

    const started = Date.now();

    // 1. Download

    const source = await downloadPlaylist();

    // 2. Parse

    log("PARSER", "Parsing source playlist");

    const entries = parsePlaylist(source);

    log(
        "PARSER",
        `Found ${entries.length} entries`
    );

    if (!entries.length) {

        throw new Error("No playlist entries found");

    }

    // 3. Filter

    log("FILTER", "Processing channels");

    const processed = processPlaylist(entries);

    if (
        processed.entries.length < CONFIG.MIN_CHANNELS
    ) {

        throw new Error(
            "No valid channels. Upload cancelled."
        );

    }

    // 4. Build

    const playlist = buildPlaylist(
        processed.entries
    );

    // 5. Upload

    await uploadPlaylist(playlist);

    // 6. Report

    const s = processed.stats;

    console.log(`
========================================
             FINAL REPORT
========================================

TOTAL CHANNELS : ${s.total}

FINAL CHANNELS : ${s.final}

PROMO REMOVED  : ${s.promo}

DUPLICATES     : ${s.duplicate}

INVALID        : ${s.invalid}

OUTPUT         : ${CONFIG.OUTPUT}

TIME           : ${Date.now() - started} ms

STATUS         : SUCCESS

========================================
`);

}

main().catch(error => {

    console.error(
        "\n[KBCT FATAL ERROR]",
        error.message
    );

    process.exitCode = 1;

});
