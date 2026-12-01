"use strict";

const CONFIG = Object.freeze({

    APP: "KBCT IPTV GENERATOR",

    VERSION: "4.0.0",

    OUTPUT: "Copy/kbct.m3u",

    BRANCH: "main",

    TIMEOUT: 30000,

    RETRIES: 3,

    SOURCES: [
        {
            name: "PRIMARY",
            url: "https://go.skym3u.dev/fgs3fc.m3u?s=85f2"
        }

        // Add another authorized public source here.
    ],

    REMOVE: [
        "promo",
        "promotion",
        "advertisement",
        "advertising",
        "skym3u",
        "sky m3u",
        "subscribe now",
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

// =================================
// HTTP REQUEST
// =================================

async function fetchWithTimeout(url) {

    const controller = new AbortController();

    const timer = setTimeout(
        () => controller.abort(),
        CONFIG.TIMEOUT
    );

    try {

        return await fetch(url, {

            headers: {

                "User-Agent":
                    "Mozilla/5.0 (compatible; KBCT-IPTV/4.0)",

                "Accept":
                    "application/x-mpegURL, application/vnd.apple.mpegurl, */*"

            },

            redirect: "follow",

            signal: controller.signal

        });

    } finally {

        clearTimeout(timer);

    }

}

// =================================
// SOURCE MANAGER
// =================================

async function downloadSource() {

    for (const source of CONFIG.SOURCES) {

        log("SOURCE", `Trying ${source.name}`);

        for (
            let attempt = 1;
            attempt <= CONFIG.RETRIES;
            attempt++
        ) {

            try {

                const response =
                    await fetchWithTimeout(source.url);

                if (!response.ok) {

                    throw new Error(
                        `HTTP ${response.status}`
                    );

                }

                const text = await response.text();

                if (!text.includes("#EXTM3U")) {

                    throw new Error(
                        "Invalid M3U playlist"
                    );

                }

                log(
                    "SUCCESS",
                    `${source.name} downloaded`
                );

                return text;

            } catch (error) {

                log(
                    "WARNING",
                    `${source.name}: ${error.message}`
                );

                if (attempt < CONFIG.RETRIES) {

                    await sleep(attempt * 2000);

                }

            }

        }

    }

    throw new Error(
        "All authorized playlist sources failed"
    );

}

// =================================
// PARSER
// =================================

function parseM3U(text) {

    const lines = text
        .replace(/^\uFEFF/, "")
        .split(/\r?\n/)
        .map(line => line.trim());

    const entries = [];

    let current = [];

    for (const line of lines) {

        if (!line) continue;

        if (line.startsWith("#EXTM3U")) continue;

        if (line.startsWith("#EXTINF:")) {

            if (current.length) {
                entries.push(current);
            }

            current = [line];

            continue;

        }

        if (!current.length) continue;

        current.push(line);

        if (/^https?:\/\//i.test(line)) {

            entries.push(current);

            current = [];

        }

    }

    if (current.length) {
        entries.push(current);
    }

    return entries;

}

// =================================
// CHANNEL HELPERS
// =================================

function channelName(entry) {

    const line = entry.find(x =>
        x.startsWith("#EXTINF:")
    );

    if (!line) return "";

    const index = line.lastIndexOf(",");

    return index < 0
        ? ""
        : line.slice(index + 1).trim();

}

function streamURL(entry) {

    return entry.find(x =>
        /^https?:\/\//i.test(x)
    ) || "";

}

// =================================
// PROMO FILTER
// =================================

function isPromo(entry) {

    const metadata = entry
        .filter(x => x.startsWith("#EXTINF:"))
        .join(" ")
        .toLowerCase();

    return CONFIG.REMOVE.some(keyword =>
        metadata.includes(keyword)
    );

}

// =================================
// CLEAN ENGINE
// =================================

function cleanPlaylist(entries) {

    const output = [];

    const seen = new Set();

    const stats = {

        total: entries.length,

        promo: 0,

        duplicate: 0,

        invalid: 0,

        final: 0

    };

    for (const entry of entries) {

        const name = channelName(entry);

        const stream = streamURL(entry);

        if (!name || !stream) {

            stats.invalid++;

            continue;

        }

        if (isPromo(entry)) {

            stats.promo++;

            continue;

        }

        try {

            const url = new URL(stream);

            if (
                !["http:", "https:"].includes(url.protocol)
            ) {
                throw new Error("Invalid URL");
            }

        } catch {

            stats.invalid++;

            continue;

        }

        if (seen.has(stream)) {

            stats.duplicate++;

            continue;

        }

        seen.add(stream);

        output.push(entry);

    }

    stats.final = output.length;

    return {
        entries: output,
        stats
    };

}

// =================================
// BUILD PLAYLIST
// =================================

function buildM3U(entries) {

    const lines = ["#EXTM3U"];

    for (const entry of entries) {

        lines.push(...entry);

    }

    return lines.join("\n") + "\n";

}

// =================================
// GITHUB UPLOAD
// =================================

async function githubUpload(content) {

    const token = process.env.GITHUB_TOKEN;

    const repository =
        process.env.GITHUB_REPOSITORY;

    if (!token || !repository) {

        throw new Error(
            "GitHub environment missing"
        );

    }

    const [owner, repo] = repository.split("/");

    const filePath = CONFIG.OUTPUT
        .split("/")
        .map(encodeURIComponent)
        .join("/");

    const endpoint =
        `${API}/repos/${owner}/${repo}/contents/${filePath}`;

    const headers = {

        "Authorization": `Bearer ${token}`,

        "Accept": "application/vnd.github+json",

        "X-GitHub-Api-Version": "2022-11-28",

        "Content-Type": "application/json"

    };

    const existingResponse = await fetch(endpoint, {

        headers

    });

    let sha = null;

    if (existingResponse.ok) {

        const existing = await existingResponse.json();

        sha = existing.sha;

        if (
            existing.content &&
            existing.encoding === "base64"
        ) {

            const oldContent = Buffer
                .from(
                    existing.content.replace(/\s/g, ""),
                    "base64"
                )
                .toString("utf8");

            if (oldContent === content) {

                log("GITHUB", "No changes");

                return;

            }

        }

    } else if (existingResponse.status !== 404) {

        throw new Error(
            `GitHub read error: ${existingResponse.status}`
        );

    }

    const payload = {

        message: "KBCT IPTV V4 Auto Update",

        content: Buffer
            .from(content)
            .toString("base64"),

        branch: CONFIG.BRANCH

    };

    if (sha) payload.sha = sha;

    const response = await fetch(endpoint, {

        method: "PUT",

        headers,

        body: JSON.stringify(payload)

    });

    const result = await response.json();

    if (!response.ok) {

        throw new Error(
            `GitHub upload error: ${JSON.stringify(result)}`
        );

    }

    log(
        "GITHUB",
        `Uploaded: ${result.commit.sha}`
    );

}

// =================================
// MAIN ENGINE
// =================================

async function main() {

    console.log(`
========================================
       KBCT IPTV GENERATOR V4
========================================
       NO PYTHON
       NO PAID PROXY
       NO PAID VPN
       GITHUB REST API
========================================
`);

    const start = Date.now();

    const source = await downloadSource();

    const entries = parseM3U(source);

    if (!entries.length) {

        throw new Error("No channels found");

    }

    const cleaned = cleanPlaylist(entries);

    if (!cleaned.entries.length) {

        throw new Error(
            "Empty result. Existing playlist preserved."
        );

    }

    const playlist = buildM3U(cleaned.entries);

    await githubUpload(playlist);

    console.log(`
========================================
             FINAL REPORT
========================================

TOTAL      : ${cleaned.stats.total}

FINAL      : ${cleaned.stats.final}

PROMO      : ${cleaned.stats.promo}

DUPLICATE  : ${cleaned.stats.duplicate}

INVALID    : ${cleaned.stats.invalid}

OUTPUT     : ${CONFIG.OUTPUT}

TIME       : ${Date.now() - start} ms

STATUS     : SUCCESS

========================================
`);

}

main().catch(error => {

    console.error(
        "[KBCT FATAL]",
        error.message
    );

    process.exitCode = 1;

});
