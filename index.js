"use strict";

const CONFIG = Object.freeze({

    APP: "KBCT IPTV GENERATOR",

    VERSION: "2.0.0",

    SOURCE:
        "https://go.skym3u.dev/fgs3fc.m3u?s=85f2",

    OUTPUT:
        "Copy/kbct.m3u",

    BRANCH: "main",

    USER_AGENT:
        "Mozilla/5.0 (Linux; Android 16) KBCT-IPTV/2.0",

    TIMEOUT: 45000,

    MAX_REDIRECTS: 8,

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
        "join our channel",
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

function requiredEnv(name) {

    const value = process.env[name];

    if (!value) {
        throw new Error(`Missing environment: ${name}`);
    }

    return value;

}

// --------------------------------------
// HTTP ENGINE
// --------------------------------------

async function request(url, options = {}, redirects = 0) {

    const controller = new AbortController();

    const timer = setTimeout(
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
                throw new Error("Redirect without location");
            }

            if (redirects >= CONFIG.MAX_REDIRECTS) {
                throw new Error("Maximum redirects reached");
            }

            return request(
                new URL(location, url).href,
                options,
                redirects + 1
            );

        }

        if (!response.ok) {

            throw new Error(
                `HTTP ${response.status}: ${url}`
            );

        }

        return response;

    } finally {

        clearTimeout(timer);

    }

}

// --------------------------------------
// SOURCE DOWNLOAD
// --------------------------------------

async function downloadPlaylist() {

    log("DOWNLOAD", "Downloading source playlist");

    const response = await request(CONFIG.SOURCE);

    const content = await response.text();

    if (!content || content.length < 10) {

        throw new Error("Source playlist is empty");

    }

    if (!content.includes("#EXTM3U")) {

        throw new Error(
            "Source is not a valid M3U playlist"
        );

    }

    log(
        "DOWNLOAD",
        `Downloaded ${content.length} characters`
    );

    return content;

}

// --------------------------------------
// PROMO DETECTION
// --------------------------------------

function isPromotional(entry) {

    const metadata = entry
        .filter(line => line.startsWith("#"))
        .join(" ")
        .toLowerCase();

    return CONFIG.REMOVE_KEYWORDS.some(keyword =>
        metadata.includes(keyword)
    );

}

// --------------------------------------
// CHANNEL INFORMATION
// --------------------------------------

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

    const extinf = entry.find(line =>
        line.startsWith("#EXTINF:")
    );

    if (!extinf) return "";

    const match = extinf.match(
        /group-title="([^"]*)"/i
    );

    return match ? match[1].trim() : "";

}

function getStream(entry) {

    return entry.find(line => {

        const value = line.trim();

        return /^https?:\/\//i.test(value);

    }) || "";

}

function normalize(value) {

    return value
        .toLowerCase()
        .replace(/[^a-z0-9]/g, "");

}

// --------------------------------------
// ADVANCED M3U PARSER
// --------------------------------------

function parsePlaylist(content) {

    const lines = content
        .replace(/^\uFEFF/, "")
        .split(/\r?\n/)
        .map(line => line.trim());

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

// --------------------------------------
// STREAM VALIDATION
// --------------------------------------

function validStream(stream) {

    if (!stream) return false;

    try {

        const url = new URL(stream);

        return (
            url.protocol === "http:" ||
            url.protocol === "https:"
        );

    } catch {

        return false;

    }

}

// --------------------------------------
// DUPLICATE ENGINE
// --------------------------------------

function processPlaylist(entries) {

    const output = [];

    const seenStreams = new Set();

    const seenChannels = new Set();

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

        const group = getGroup(entry);

        if (!name || !validStream(stream)) {

            stats.invalid++;

            continue;

        }

        // Remove promotional metadata only.
        // Stream URLs and key references are preserved.

        if (isPromotional(entry)) {

            stats.promo++;

            continue;

        }

        // Exact duplicate stream detection.

        const streamKey = stream.trim();

        if (seenStreams.has(streamKey)) {

            stats.duplicate++;

            continue;

        }

        // Duplicate channel detection.

        const channelKey =
            normalize(name) + "|" + normalize(group);

        if (seenChannels.has(channelKey)) {

            stats.duplicate++;

            continue;

        }

        seenStreams.add(streamKey);

        seenChannels.add(channelKey);

        output.push(entry);

    }

    stats.final = output.length;

    return {

        entries: output,

        stats

    };

}

// --------------------------------------
// PLAYLIST BUILDER
// --------------------------------------

function buildPlaylist(entries) {

    const output = ["#EXTM3U"];

    for (const entry of entries) {

        output.push(...entry);

    }

    return output.join("\n") + "\n";

}

// --------------------------------------
// GITHUB API ENGINE
// --------------------------------------

async function githubRequest(url, options = {}) {

    const token = requiredEnv("GITHUB_TOKEN");

    const response = await request(url, {

        ...options,

        headers: {

            "Authorization": `Bearer ${token}`,

            "Accept": "application/vnd.github+json",

            "X-GitHub-Api-Version": "2022-11-28",

            "Content-Type": "application/json",

            ...options.headers

        }

    });

    return response;

}

// --------------------------------------
// UPLOAD ENGINE
// --------------------------------------

async function uploadToGitHub(content) {

    const repository = requiredEnv("GITHUB_REPOSITORY");

    const [owner, repo] = repository.split("/");

    if (!owner || !repo) {

        throw new Error("Invalid GitHub repository");

    }

    const encodedPath = CONFIG.OUTPUT
        .split("/")
        .map(encodeURIComponent)
        .join("/");

    const endpoint =
        `${API}/repos/${owner}/${repo}/contents/${encodedPath}`;

    log("GITHUB", "Checking existing output");

    let existingSha = null;

    const existingResponse = await fetch(endpoint, {

        headers: {

            "Authorization":
                `Bearer ${requiredEnv("GITHUB_TOKEN")}`,

            "Accept":
                "application/vnd.github+json",

            "X-GitHub-Api-Version":
                "2022-11-28"

        }

    });

    if (existingResponse.ok) {

        const data = await existingResponse.json();

        existingSha = data.sha;

        const oldContent = await fetch(data.download_url, {
            headers: {
                "User-Agent": CONFIG.USER_AGENT
            }
        });

        if (oldContent.ok) {

            const oldText = await oldContent.text();

            if (oldText === content) {

                log("GITHUB", "Playlist unchanged");

                return;

            }

        }

    } else if (existingResponse.status !== 404) {

        throw new Error(
            `GitHub API error: ${existingResponse.status}`
        );

    }

    const payload = {

        message: "KBCT IPTV Auto Update",

        content: Buffer
            .from(content, "utf8")
            .toString("base64"),

        branch: CONFIG.BRANCH

    };

    if (existingSha) {

        payload.sha = existingSha;

    }

    log("GITHUB", "Uploading playlist");

    const response = await githubRequest(
        endpoint,
        {

            method: "PUT",

            body: JSON.stringify(payload)

        }
    );

    const result = await response.json();

    if (!response.ok) {

        throw new Error(
            `Upload failed: ${JSON.stringify(result)}`
        );

    }

    log("GITHUB", "Upload successful");

    log(
        "GITHUB",
        `Commit: ${result.commit.sha}`
    );

}

// --------------------------------------
// MAIN ENGINE
// --------------------------------------

async function main() {

    console.log(`
========================================
       KBCT IPTV GENERATOR V2
========================================
       ADVANCED JAVASCRIPT ENGINE
       NO PYTHON / NO GIT CHECKOUT
========================================
`);

    const started = Date.now();

    const source = await downloadPlaylist();

    log("PARSER", "Parsing playlist");

    const entries = parsePlaylist(source);

    log("PARSER", `Detected ${entries.length} entries`);

    if (!entries.length) {

        throw new Error("No channels detected");

    }

    log("FILTER", "Running advanced filtering");

    const processed = processPlaylist(entries);

    if (
        processed.entries.length < CONFIG.MIN_CHANNELS
    ) {

        throw new Error(
            "No valid channels. Upload cancelled."
        );

    }

    const playlist = buildPlaylist(
        processed.entries
    );

    log("UPLOAD", "Preparing GitHub upload");

    await uploadToGitHub(playlist);

    const stats = processed.stats;

    console.log(`
========================================
              FINAL REPORT
========================================

Source Channels : ${stats.total}

Final Channels  : ${stats.final}

Promo Removed   : ${stats.promo}

Duplicates      : ${stats.duplicate}

Invalid         : ${stats.invalid}

Output          : ${CONFIG.OUTPUT}

Execution Time  : ${Date.now() - started} ms

Status          : SUCCESS

========================================
`);

}

main().catch(error => {

    console.error("\n[KBCT ERROR]", error.message);

    process.exitCode = 1;

});
