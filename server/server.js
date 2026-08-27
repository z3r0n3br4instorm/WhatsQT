import express from 'express';
import http from 'http';
import { WebSocketServer, WebSocket } from 'ws';
import cors from 'cors';
import multer from 'multer';
import qrcode from 'qrcode';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pkg from 'whatsapp-web.js';
const { Client, LocalAuth, MessageMedia } = pkg;

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = process.env.PORT || 3000;
// Loopback by default: the session this server holds is a live WhatsApp account,
// so it is never network-exposed unless HOST is set explicitly. The container
// image sets HOST=0.0.0.0 because Docker forwards into the container's interface.
const HOST = process.env.HOST || '127.0.0.1';
const AUTH_TOKEN = process.env.AUTH_TOKEN || '';

const upload = multer({ dest: path.join(__dirname, '.temp_uploads') });

// Ensure upload directory exists
if (!fs.existsSync(path.join(__dirname, '.temp_uploads'))) {
    fs.mkdirSync(path.join(__dirname, '.temp_uploads'), { recursive: true });
}

const app = express();
app.use(cors());
app.use(express.json({ limit: '50mb' }));
app.use(express.urlencoded({ extended: true, limit: '50mb' }));

// Simple token middleware if AUTH_TOKEN is set
const authMiddleware = (req, res, next) => {
    if (AUTH_TOKEN) {
        const token = req.headers['x-auth-token'] || req.query.token;
        if (token !== AUTH_TOKEN) {
            return res.status(401).json({ error: 'Unauthorized: Invalid auth token' });
        }
    }
    next();
};

app.use('/api', authMiddleware);

const server = http.createServer(app);
const wss = new WebSocketServer({ server });

// State
let clientState = 'INITIALIZING'; // 'INITIALIZING', 'QR_READY', 'AUTHENTICATING', 'READY', 'DISCONNECTED'
let latestQrRaw = null;
let latestQrDataUrl = null;
let clientUserInfo = null;

// Initialize WhatsApp Web Client
let client = null;

function broadcast(event, data) {
    const payload = JSON.stringify({ event, data, timestamp: Date.now() });
    wss.clients.forEach((ws) => {
        if (ws.readyState === WebSocket.OPEN) {
            ws.send(payload);
        }
    });
}

function cleanChromiumLocks(dirPath) {
    if (!fs.existsSync(dirPath)) return;
    try {
        const entries = fs.readdirSync(dirPath, { withFileTypes: true });
        for (const entry of entries) {
            const fullPath = path.join(dirPath, entry.name);
            if (entry.isDirectory()) {
                cleanChromiumLocks(fullPath);
            } else if (
                entry.name.startsWith('Singleton') ||
                entry.name === 'parent_pid' ||
                entry.name.includes('.lock')
            ) {
                try {
                    fs.unlinkSync(fullPath);
                    console.log(`[WhatsApp] Removed stale Chromium lock: ${fullPath}`);
                } catch (e) {
                    console.warn(`[WhatsApp] Failed to remove lock file ${fullPath}:`, e.message);
                }
            }
        }
    } catch (e) {
        console.warn(`[WhatsApp] Error cleaning locks in ${dirPath}:`, e.message);
    }
}

function initWhatsAppClient() {
    if (client) {
        try {
            client.destroy();
        } catch (e) {
            console.error('Error destroying previous client:', e);
        }
    }

    // Clean stale lock files from previous Docker / Chromium runs
    const authDataPath = path.join(__dirname, '.wwebjs_auth');
    cleanChromiumLocks(authDataPath);

    clientState = 'INITIALIZING';
    latestQrRaw = null;
    latestQrDataUrl = null;
    clientUserInfo = null;
    broadcast('state_change', { state: clientState });

    const findChromium = () => {
        if (process.env.PUPPETEER_EXECUTABLE_PATH) return process.env.PUPPETEER_EXECUTABLE_PATH;
        const candidates = ['/usr/sbin/chromium', '/usr/bin/chromium', '/usr/bin/google-chrome-stable', '/usr/bin/google-chrome', '/usr/bin/chromium-browser'];
        for (const p of candidates) {
            if (fs.existsSync(p)) return p;
        }
        return undefined;
    };

    const chromiumPath = findChromium();
    if (chromiumPath) {
        console.log(`[WhatsApp] Using system Chromium executable: ${chromiumPath}`);
    }

    client = new Client({
        authStrategy: new LocalAuth({
            dataPath: authDataPath
        }),
        puppeteer: {
            headless: true,
            executablePath: chromiumPath,
            args: [
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-dev-shm-usage',
                '--disable-accelerated-2d-canvas',
                '--no-first-run',
                '--no-zygote',
                '--disable-gpu',
                '--disable-extensions',
                '--disable-default-apps'
            ]
        }
    });

    client.on('qr', async (qr) => {
        console.log('[WhatsApp] QR code received');
        clientState = 'QR_READY';
        latestQrRaw = qr;
        try {
            latestQrDataUrl = await qrcode.toDataURL(qr, { margin: 2, scale: 8 });
        } catch (err) {
            console.error('Error generating QR data URL:', err);
        }
        broadcast('qr', { qrRaw: latestQrRaw, qrDataUrl: latestQrDataUrl });
        broadcast('state_change', { state: clientState });
    });

    client.on('authenticated', () => {
        console.log('[WhatsApp] Authenticated successfully');
        clientState = 'AUTHENTICATED';
        latestQrRaw = null;
        latestQrDataUrl = null;
        broadcast('authenticated', {});
        broadcast('state_change', { state: clientState });
    });

    client.on('auth_failure', (msg) => {
        console.error('[WhatsApp] Authentication failure:', msg);
        clientState = 'DISCONNECTED';
        broadcast('auth_failure', { message: msg });
        broadcast('state_change', { state: clientState });
    });

    client.on('ready', async () => {
        console.log('[WhatsApp] Client is READY!');
        clientState = 'READY';
        latestQrRaw = null;
        latestQrDataUrl = null;
        clientUserInfo = client.info;
        broadcast('ready', { user: client.info });
        broadcast('state_change', { state: clientState });
    });

    client.on('disconnected', (reason) => {
        console.log('[WhatsApp] Client disconnected:', reason);
        clientState = 'DISCONNECTED';
        latestQrRaw = null;
        latestQrDataUrl = null;
        clientUserInfo = null;
        broadcast('disconnected', { reason });
        broadcast('state_change', { state: clientState });
    });

    client.on('message', async (msg) => {
        try {
            if (msg.isStatus || msg.from === 'status@broadcast' || msg.to === 'status@broadcast' || (msg.id && msg.id.remote === 'status@broadcast') || (msg.id && msg.id.remote && msg.id.remote.endsWith('@broadcast'))) {
                return;
            }
            const formatted = await enrichIdentity(formatMessage(msg));
            if (formatted && !formatted.isStatus) {
                broadcast('message', formatted);
            }
        } catch (e) {
            console.error('Error handling message event:', e);
        }
    });

    client.on('message_create', async (msg) => {
        // Includes sent messages by self
        try {
            if (msg.fromMe) {
                if (msg.isStatus || msg.from === 'status@broadcast' || msg.to === 'status@broadcast' || (msg.id && msg.id.remote === 'status@broadcast') || (msg.id && msg.id.remote && msg.id.remote.endsWith('@broadcast'))) {
                    return;
                }
                const formatted = await enrichIdentity(formatMessage(msg));
                if (formatted && !formatted.isStatus) {
                    broadcast('message_create', formatted);
                }
            }
        } catch (e) {
            console.error('Error handling message_create event:', e);
        }
    });

    client.on('message_ack', (msg, ack) => {
        broadcast('message_ack', {
            id: msg.id._serialized,
            chatId: msg.id.remote,
            ack: ack // 1=sent, 2=received, 3=read, 4=played
        });
    });

    client.on('message_revoke_everyone', async (after, before) => {
        const msgId = (after && after.id && after.id._serialized) || (before && before.id && before.id._serialized) || (after && after.protocolMessageKey && after.protocolMessageKey._serialized) || (after ? String(after.id) : null);
        const chatId = (after && after.to) || (after && after.from) || (before && before.to) || (before && before.from);
        broadcast('message_revoke', {
            id: msgId,
            chatId: chatId,
            everyone: true
        });
        broadcast('message_deleted', {
            messageId: msgId,
            chatId: chatId,
            everyone: true
        });
    });

    client.on('message_revoke_me', async (msg) => {
        const msgId = msg && msg.id && (msg.id._serialized || msg.id);
        const chatId = msg && (msg.to || msg.from);
        broadcast('message_deleted', {
            messageId: msgId,
            chatId: chatId,
            everyone: false
        });
    });

    client.initialize().catch((err) => {
        console.error('[WhatsApp] Failed to initialize client:', err);
        clientState = 'DISCONNECTED';
        broadcast('state_change', { state: clientState, error: err.message });
        console.log('[WhatsApp] Will automatically retry initialization in 5 seconds...');
        setTimeout(() => {
            if (clientState === 'DISCONNECTED') {
                initWhatsAppClient();
            }
        }, 5000);
    });
}

// WhatsApp now addresses many senders by @lid, an opaque identifier that is not
// a phone number. Live message events arrive without a contact model attached,
// so the id has to be resolved in the page context before the client can show
// anything a human recognises. Results are cached: this runs per new sender,
// not per message.
const identityCache = new Map();            // id -> { name, phone, at }
const IDENTITY_TTL_MS = 30 * 60 * 1000;

function looksLikeLid(idStr) {
    if (!idStr) return false;
    if (idStr.endsWith('@lid')) return true;
    const bare = String(idStr).split('@')[0].split(':')[0];
    return /^\d+$/.test(bare) && bare.length > 15;   // E.164 caps at 15 digits
}

async function resolveIdentity(idStr) {
    if (!idStr || typeof idStr !== 'string') return null;

    const cached = identityCache.get(idStr);
    if (cached && Date.now() - cached.at < IDENTITY_TTL_MS) return cached;
    if (!client || !client.pupPage) return null;

    let found = null;
    try {
        found = await client.pupPage.evaluate((target) => {
            const asStr = (v) => (typeof v === 'string' && v.trim() ? v.trim() : '');
            const widStr = (w) => {
                if (!w) return '';
                if (typeof w === 'string') return w;
                return asStr(w._serialized) || asStr(w.$1) || '';
            };
            const contactName = (ct) => {
                if (!ct) return '';
                return asStr(ct.name) || asStr(ct.displayName) || asStr(ct.formattedName)
                    || asStr(ct.pushname) || asStr(ct.verifiedName) || asStr(ct.notifyName)
                    || asStr(ct.shortName) || '';
            };
            const coll = (window.Store && window.Store.Contact) || null;
            const get = (key) => {
                if (!coll || !key) return null;
                try { return coll.get(key) || null; } catch (e) { return null; }
            };

            let name = contactName(get(target)) || contactName(get(target.split('@')[0]));
            let phone = '';

            if (target.endsWith('@lid')) {
                try {
                    const factory = window.require('WAWebWidFactory');
                    const contactApi = window.require('WAWebApiContact');
                    if (factory && contactApi && contactApi.getPhoneNumber) {
                        const phoneWid = contactApi.getPhoneNumber(factory.createWid(target));
                        if (phoneWid) {
                            const phoneStr = widStr(phoneWid);
                            phone = asStr(phoneWid.user) || (phoneStr ? phoneStr.split('@')[0] : '');
                            if (!name) {
                                name = contactName(get(phoneStr)) || contactName(get(phoneWid))
                                    || contactName(get(phone));
                            }
                        }
                    }
                } catch (e) {}
            } else {
                const bare = target.split('@')[0];
                if (/^\d+$/.test(bare) && bare.length <= 15) phone = bare;
            }

            return { name: name || '', phone: phone || '' };
        }, idStr);
    } catch (e) {
        found = null;
    }

    const entry = {
        name: (found && found.name) || '',
        phone: (found && found.phone) || '',
        at: Date.now()
    };
    identityCache.set(idStr, entry);
    return entry;
}

// Fills in a sender's real name and phone number for events that arrive without
// them. Only called for live messages: the history endpoint already resolves
// names inside the page.
async function enrichIdentity(formatted) {
    if (!formatted) return formatted;

    const senderId = formatted.author || formatted.from || '';
    if (!senderId || senderId.endsWith('@g.us')) return formatted;

    const needsName = !formatted.authorName;
    if (!needsName && !looksLikeLid(senderId)) {
        const bare = senderId.split('@')[0];
        if (/^\d+$/.test(bare) && bare.length <= 15) formatted.authorPhone = bare;
        return formatted;
    }

    const ident = await resolveIdentity(senderId);
    if (ident) {
        if (needsName && ident.name) formatted.authorName = ident.name;
        if (ident.phone) formatted.authorPhone = ident.phone;
    }
    return formatted;
}

// Helper to format message object cleanly without extra Puppeteer evaluations
function formatMessage(msg) {
    if (!msg) return null;
    let msgId = '';
    if (msg.id) {
        if (typeof msg.id === 'string') {
            msgId = msg.id;
        } else if (msg.id._serialized) {
            msgId = msg.id._serialized;
        } else if (msg.id.$1) {
            msgId = msg.id.$1;
        } else if (msg.id.id) {
            msgId = msg.id.id;
        } else {
            msgId = String(msg.id);
        }
    } else {
        msgId = `msg_${Date.now()}`;
    }

    let fromStr = msg.from ? (typeof msg.from === 'string' ? msg.from : (msg.from._serialized || '')) : '';
    let toStr = msg.to ? (typeof msg.to === 'string' ? msg.to : (msg.to._serialized || '')) : '';

    let quotedSummary = null;
    try {
        if (msg.hasQuotedMsg || (msg._data && (msg._data.quotedMsg || msg._data.quotedParticipant || msg._data.quotedStanzaID))) {
            const q = (msg._data && msg._data.quotedMsg) || msg.quotedMsg;
            if (q) {
                const qFrom = q.from ? (typeof q.from === 'string' ? q.from : (q.from._serialized || '')) : (msg._data?.quotedParticipant?._serialized || '');
                quotedSummary = {
                    id: q.id ? (q.id._serialized || q.id) : (q._serialized || ''),
                    body: q.body || q.caption || '',
                    type: q.type || 'chat',
                    from: qFrom,
                    authorName: q.notifyName || (q._data && q._data.notifyName) || null,
                    fromMe: Boolean(q.fromMe),
                    hasMedia: Boolean(q.hasMedia)
                };
            } else if (msg._data && (msg._data.quotedStanzaID || msg._data.quotedParticipant)) {
                quotedSummary = {
                    id: msg._data.quotedStanzaID || '',
                    body: '',
                    type: 'chat',
                    from: msg._data.quotedParticipant ? (msg._data.quotedParticipant._serialized || msg._data.quotedParticipant) : '',
                    authorName: null,
                    fromMe: false,
                    hasMedia: false
                };
            }
        }
    } catch (e) {}

    const mediaTypes = ['image', 'video', 'audio', 'ptt', 'document', 'sticker'];
    const hasMedia = Boolean(msg.hasMedia || mediaTypes.includes(msg.type));

    const isStatus = Boolean(
        msg.isStatus ||
        msg.from === 'status@broadcast' ||
        msg.to === 'status@broadcast' ||
        (msg.id && (msg.id.remote === 'status@broadcast' || (typeof msg.id._serialized === 'string' && msg.id._serialized.includes('status@broadcast')))) ||
        (msg.id && msg.id.remote && String(msg.id.remote).endsWith('@broadcast'))
    );

    const nameStr = (v) => (typeof v === 'string' && v.trim() ? v.trim() : '');
    const authorName = nameStr(msg.authorName) || nameStr(msg.notifyName)
        || nameStr(msg._data && msg._data.notifyName)
        || (msg.contact && (nameStr(msg.contact.name) || nameStr(msg.contact.pushname)
            || nameStr(msg.contact.formattedName) || nameStr(msg.contact.displayName)))
        || null;

    return {
        id: msgId,
        from: fromStr,
        to: toStr,
        author: msg.author ? (typeof msg.author === 'string' ? msg.author : (msg.author._serialized || '')) : null,
        authorName: authorName,
        authorPhone: '',
        body: msg.body || msg.caption || '',
        type: msg.type || 'chat',
        timestamp: msg.timestamp || msg.t || Math.floor(Date.now() / 1000),
        fromMe: Boolean(msg.fromMe !== undefined ? msg.fromMe : (msg.id && msg.id.fromMe)),
        hasMedia: hasMedia,
        mediaKey: msg.mediaKey || null,
        isForwarded: Boolean(msg.isForwarded),
        isStatus: isStatus,
        isStarred: Boolean(msg.isStarred),
        ack: msg.ack !== undefined ? msg.ack : 1,
        hasQuotedMsg: Boolean(quotedSummary),
        quotedMsg: quotedSummary,
        duration: msg.duration || null,
        location: msg.location || null
    };
}

// Helper to format chat object cleanly and instantly
function formatChat(chat) {
    if (!chat) return null;
    let chatId = '';
    if (chat.id) {
        chatId = typeof chat.id === 'string' ? chat.id : (chat.id._serialized || '');
    }

    if (!chatId || chatId === 'status@broadcast' || chatId.endsWith('@broadcast') || chat.isStatus) {
        return null;
    }

    const lastMsg = chat.lastMessage ? {
        id: chat.lastMessage.id ? (chat.lastMessage.id._serialized || chat.lastMessage.id) : null,
        body: chat.lastMessage.body || '',
        type: chat.lastMessage.type || 'chat',
        timestamp: chat.lastMessage.timestamp,
        fromMe: Boolean(chat.lastMessage.fromMe),
        ack: chat.lastMessage.ack
    } : null;

    // Only real strings: these fields are objects on newer WhatsApp models.
    const str = (v) => (typeof v === 'string' && v.trim() ? v.trim() : '');

    let chatName = str(chat.name) || str(chat.formattedTitle);
    if (!chatName && chat.contact) {
        chatName = str(chat.contact.name) || str(chat.contact.displayName)
            || str(chat.contact.formattedName) || str(chat.contact.pushname)
            || str(chat.contact.verifiedName);
    }

    let phoneNumber = '';
    if (chat.id && !chatId.endsWith('@lid') && !chat.isGroup) {
        phoneNumber = str(chat.id.user);
    }

        const muteExp = chat.muteExpiration || (chat.mute ? chat.mute.expiration : 0) || 0;
        const isMuted = Boolean(chat.isMuted || (muteExp === -1 || (muteExp > 0 && muteExp * 1000 > Date.now()) || (muteExp !== 0 && chat.mute && chat.mute.isMuted !== false)));

        return {
            id: chatId,
            name: chatName,
            phoneNumber: phoneNumber,
            isGroup: Boolean(chat.isGroup),
            isReadOnly: Boolean(chat.isReadOnly),
            unreadCount: chat.unreadCount || 0,
            timestamp: chat.timestamp || (lastMsg ? lastMsg.timestamp : 0),
            pinned: Boolean(chat.pinned),
            archived: Boolean(chat.archived),
            isMuted: isMuted,
            muteExpiration: muteExp,
            lastMessage: lastMsg,
            profilePicUrl: null
        };
    }

// WebSocket Connection handler
wss.on('connection', (ws) => {
    // Send immediate initial status
    ws.send(JSON.stringify({
        event: 'init',
        data: {
            state: clientState,
            qrRaw: latestQrRaw,
            qrDataUrl: latestQrDataUrl,
            user: clientUserInfo
        },
        timestamp: Date.now()
    }));

    ws.on('message', async (message) => {
        try {
            const parsed = JSON.parse(message.toString());
            if (parsed.action === 'ping') {
                ws.send(JSON.stringify({ event: 'pong', timestamp: Date.now() }));
            }
        } catch (e) {
            console.error('WS message parse error:', e);
        }
    });
});

// REST API Endpoints

// Server status
app.get('/api/status', (req, res) => {
    res.json({
        state: clientState,
        qrRaw: latestQrRaw,
        qrDataUrl: latestQrDataUrl,
        user: clientUserInfo
    });
});

// Restart / reconnect WhatsApp client
app.post('/api/auth/restart', (req, res) => {
    initWhatsAppClient();
    res.json({ success: true, message: 'Restarting WhatsApp Web instance...' });
});

// Logout and clear session
app.post('/api/auth/logout', async (req, res) => {
    try {
        if (client) {
            await client.logout();
        }
        res.json({ success: true, message: 'Logged out successfully' });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Request pairing code by phone number
app.post('/api/auth/pair-code', async (req, res) => {
    let { phoneNumber } = req.body;
    if (!phoneNumber) {
        return res.status(400).json({ error: 'Phone number is required' });
    }
    // Remove all non-numeric characters (+, spaces, dashes)
    phoneNumber = String(phoneNumber).replace(/[^0-9]/g, '');
    console.log(`[WhatsApp] Requesting pairing code for sanitized number: ${phoneNumber}`);
    try {
        if (!client) {
            return res.status(400).json({ error: 'WhatsApp client is not initialized' });
        }
        const code = await client.requestPairingCode(phoneNumber);
        console.log(`[WhatsApp] Pairing code generated: ${code}`);
        res.json({ success: true, pairingCode: code });
    } catch (e) {
        console.error('[WhatsApp] Failed to request pairing code:', e);
        res.status(500).json({ error: e.message || 'Failed to request pairing code' });
    }
});

// Get list of all chats
app.get('/api/chats', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready', state: clientState });
    }
    try {
        // Direct safe evaluate from WhatsApp Store.Chat
        let rawChats = [];
        try {
            rawChats = await client.pupPage.evaluate(() => {
                const getCollection = () => {
                    if (window.Store && window.Store.Chat) return window.Store.Chat;
                    try {
                        const coll = window.require('WAWebCollections');
                        if (coll && coll.Chat) return coll.Chat;
                    } catch (e) {}
                    return null;
                };

                const getContactColl = () => {
                    if (window.Store && window.Store.Contact) return window.Store.Contact;
                    try {
                        const coll = window.require('WAWebCollections');
                        if (coll && coll.Contact) return coll.Contact;
                    } catch (e) {}
                    return null;
                };

                const chatColl = getCollection();
                const contactColl = getContactColl();
                if (!chatColl) return [];

                // WhatsApp models expose several of these fields as objects or
                // getters, not plain strings. Anything that is not a real string
                // must be discarded, otherwise a truthy object short-circuits
                // every remaining name lookup and serialises out as {}.
                const asStr = (v) => (typeof v === 'string' && v.trim() ? v.trim() : '');
                const widStr = (w) => {
                    if (!w) return '';
                    if (typeof w === 'string') return w;
                    return asStr(w._serialized) || asStr(w.$1) || '';
                };
                const contactName = (ct) => {
                    if (!ct) return '';
                    return asStr(ct.name) || asStr(ct.displayName) || asStr(ct.formattedName)
                        || asStr(ct.pushname) || asStr(ct.verifiedName) || asStr(ct.notifyName)
                        || asStr(ct.shortName) || '';
                };
                const getContact = (key) => {
                    if (!contactColl || !key) return null;
                    try { return contactColl.get(key) || null; } catch (e) { return null; }
                };
                // Maps a @lid identifier back to the real phone-number wid.
                const phoneWidFromLid = (idStr) => {
                    try {
                        const factory = window.require('WAWebWidFactory');
                        const contactApi = window.require('WAWebApiContact');
                        if (!factory || !contactApi || !contactApi.getPhoneNumber) return null;
                        return contactApi.getPhoneNumber(factory.createWid(idStr)) || null;
                    } catch (e) { return null; }
                };

                // Contacts are keyed by phone-number JID while chats increasingly
                // use @lid, so build a lid -> name index from the contact side as
                // well. The reverse mapping is often cached when the forward one
                // is not, which resolves names a plain lookup would miss.
                const lidNameIndex = {};
                try {
                    const contactApi = window.require('WAWebApiContact');
                    const contacts = contactColl
                        ? (contactColl.getModelsArray ? contactColl.getModelsArray() : (contactColl._models || []))
                        : [];
                    for (const ct of contacts) {
                        const ctName = contactName(ct);
                        if (!ctName || !ct.id) continue;
                        const ctIdStr = widStr(ct.id);
                        if (ctIdStr.endsWith('@lid')) {
                            lidNameIndex[ctIdStr] = ctName;
                            continue;
                        }
                        if (contactApi && contactApi.getCurrentLid) {
                            try {
                                const lidStr = widStr(contactApi.getCurrentLid(ct.id));
                                if (lidStr) lidNameIndex[lidStr] = ctName;
                            } catch (e) {}
                        }
                    }
                } catch (e) {}

                const models = chatColl.getModelsArray ? chatColl.getModelsArray() : (chatColl._models || []);
                return models.map((c) => {
                    try {
                        const cIdStr = c.id ? (c.id._serialized || String(c.id)) : '';
                        if (!cIdStr || cIdStr === 'status@broadcast' || cIdStr.endsWith('@broadcast') || c.isStatus) {
                            return null;
                        }

                        let lastMsg = null;
                        let lastNotifyName = '';
                        if (c.msgs && typeof c.msgs.last === 'function') {
                            const last = c.msgs.last();
                            if (last) {
                                if (!(last.id && last.id.fromMe)) {
                                    lastNotifyName = asStr(last.notifyName)
                                        || asStr(last._data && last._data.notifyName);
                                }
                                lastMsg = {
                                    id: last.id ? (last.id._serialized || String(last.id)) : null,
                                    body: last.body || (last.caption || ''),
                                    type: last.type || 'chat',
                                    timestamp: last.t || last.timestamp || 0,
                                    fromMe: Boolean(last.id && last.id.fromMe),
                                    ack: last.ack !== undefined ? last.ack : 0
                                };
                            }
                        }
                        const msgTs = lastMsg ? (lastMsg.timestamp || 0) : 0;
                        const chatTs = Math.max(c.t || 0, c.conversationTimestamp || 0, msgTs);
                        const isPinned = Boolean(c.pin || c.pinned || (c.attributes && c.attributes.pin));
                        const isGrp = Boolean(c.isGroup || (c.id && (String(c.id).endsWith('@g.us') || (c.id._serialized && c.id._serialized.endsWith('@g.us')))));

                        // Resolve full contact name with highest fidelity
                        let name = asStr(c.name) || asStr(c.title) || asStr(c.formattedTitle);
                        if (!name && typeof c.formattedTitle === 'function') {
                            try { name = asStr(c.formattedTitle()); } catch(e) {}
                        }
                        if (!name && typeof c.getName === 'function') {
                            try { name = asStr(c.getName()); } catch(e) {}
                        }
                        if (!name) {
                            name = contactName(getContact(cIdStr))
                                || contactName(c.id ? getContact(c.id) : null)
                                || contactName(c.contact);
                        }

                        // Chats addressed by @lid carry an opaque identifier rather
                        // than a phone number. Map it back to the real number so the
                        // contact can be looked up (and shown) properly.
                        let phoneNumber = '';
                        const isLidChat = cIdStr.endsWith('@lid') || (c.id && c.id.server === 'lid');
                        if (isLidChat) {
                            if (!name) name = asStr(lidNameIndex[cIdStr]);
                            const phoneWid = phoneWidFromLid(cIdStr);
                            if (phoneWid) {
                                const phoneStr = widStr(phoneWid);
                                phoneNumber = asStr(phoneWid.user) || (phoneStr ? phoneStr.split('@')[0] : '');
                                if (!name) {
                                    name = contactName(getContact(phoneStr))
                                        || contactName(getContact(phoneWid))
                                        || contactName(getContact(phoneNumber));
                                }
                            }
                        } else if (!isGrp && c.id) {
                            phoneNumber = asStr(c.id.user);
                        }

                        // Nothing saved for this contact: fall back to the pushname
                        // they broadcast on their most recent message.
                        if (!name) name = lastNotifyName;

                        const muteExp = c.mute ? (c.mute.expiration || 0) : 0;
                        const isMuted = Boolean(c.isMuted || (muteExp === -1 || (muteExp > 0 && muteExp * 1000 > Date.now()) || (muteExp !== 0 && c.mute && c.mute.isMuted !== false)));

                        return {
                            id: cIdStr,
                            name: name,
                            phoneNumber: phoneNumber,
                            isGroup: isGrp,
                            isReadOnly: Boolean(c.isReadOnly),
                            unreadCount: c.unreadCount || 0,
                            timestamp: chatTs,
                            pinned: isPinned,
                            archived: Boolean(c.archive || c.archived),
                            isMuted: isMuted,
                            muteExpiration: muteExp,
                            lastMessage: lastMsg,
                            profilePicUrl: null
                        };
                    } catch (err) {
                        return null;
                    }
                }).filter(Boolean);
            });
        } catch (evalErr) {
            console.warn('[WhatsApp] Direct evaluate fallback to client.getChats:', evalErr.message);
        }

        if (rawChats && rawChats.length > 0) {
            rawChats.sort((a, b) => {
                if (Boolean(a.pinned) !== Boolean(b.pinned)) {
                    return a.pinned ? -1 : 1;
                }
                return (b.timestamp || 0) - (a.timestamp || 0);
            });
            return res.json({ chats: rawChats });
        }

        // Fallback to library getChats
        const chats = await client.getChats();
        const formattedList = chats.map(chat => formatChat(chat)).filter(Boolean);
        formattedList.sort((a, b) => {
            if (Boolean(a.pinned) !== Boolean(b.pinned)) {
                return a.pinned ? -1 : 1;
            }
            return (b.timestamp || 0) - (a.timestamp || 0);
        });
        res.json({ chats: formattedList });
    } catch (e) {
        console.error('[WhatsApp] Failed to get chats:', e);
        res.status(500).json({ error: e.message || 'Failed to get chats' });
    }
});

// Get messages for a specific chat
app.get('/api/chats/:chatId/messages', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const limit = parseInt(req.query.limit || '50', 10);

        const rawMessages = await client.pupPage.evaluate(async (targetChatId, targetLimit) => {
            try {
                const chat = await window.WWebJS.getChat(targetChatId, { getAsModel: false });
                if (!chat || !chat.msgs) return [];

                let msgs = chat.msgs.getModelsArray ? chat.msgs.getModelsArray() : (chat.msgs._models || []);

                if (targetLimit > 0 && msgs.length < targetLimit) {
                    try {
                        const loader = window.require ? window.require('WAWebChatLoadMessages') : null;
                        if (loader && loader.loadEarlierMsgs) {
                            const loaded = await loader.loadEarlierMsgs({ chat });
                            if (loaded && loaded.length) {
                                msgs = [...loaded, ...msgs];
                            }
                        }
                    } catch (e) {}
                }

                if (msgs.length > targetLimit) {
                    msgs = msgs.slice(-targetLimit);
                }

                // Only real strings survive: several of these model fields are
                // objects, and a truthy object would poison the name map.
                const asStr = (v) => (typeof v === 'string' && v.trim() ? v.trim() : '');
                const widStr = (w) => {
                    if (!w) return '';
                    if (typeof w === 'string') return w;
                    return asStr(w._serialized) || asStr(w.$1) || '';
                };
                const contactName = (ct) => {
                    if (!ct) return '';
                    return asStr(ct.name) || asStr(ct.displayName) || asStr(ct.formattedName)
                        || asStr(ct.pushname) || asStr(ct.verifiedName) || asStr(ct.notifyName)
                        || asStr(ct.shortName) || '';
                };
                // Resolves @lid participants back to their phone-number wid.
                const phoneWidFromLid = (idStr) => {
                    if (!idStr || !idStr.endsWith('@lid')) return null;
                    try {
                        const factory = window.require('WAWebWidFactory');
                        const contactApi = window.require('WAWebApiContact');
                        if (!factory || !contactApi || !contactApi.getPhoneNumber) return null;
                        return contactApi.getPhoneNumber(factory.createWid(idStr)) || null;
                    } catch (e) { return null; }
                };

                // Build a comprehensive name map for all group participants and contacts
                const participantMap = {};
                try {
                    const gm = chat.groupMetadata || (window.Store && window.Store.GroupMetadata && window.Store.GroupMetadata.get(targetChatId));
                    if (gm && gm.participants) {
                        const pList = gm.participants.getModelsArray ? gm.participants.getModelsArray() : (gm.participants._models || gm.participants);
                        for (const p of pList) {
                            const pId = widStr(p.id);
                            const pUser = p.id ? asStr(p.id.user) : '';
                            const coll = window.Store && window.Store.Contact;
                            let pContact = p.contact;
                            if (!pContact && coll) {
                                try {
                                    pContact = coll.get(p.id) || (pUser ? coll.get(pUser) : null);
                                } catch (e) {}
                            }
                            let pName = contactName(pContact) || asStr(p.pushname) || asStr(p.name);

                            // Participants are increasingly @lid; resolve via phone.
                            let pPhone = '';
                            const phoneWid = phoneWidFromLid(pId);
                            if (phoneWid) {
                                const phoneStr = widStr(phoneWid);
                                pPhone = asStr(phoneWid.user) || (phoneStr ? phoneStr.split('@')[0] : '');
                                if (!pName && coll) {
                                    try {
                                        pName = contactName(coll.get(phoneStr) || coll.get(phoneWid)
                                            || (pPhone ? coll.get(pPhone) : null));
                                    } catch (e) {}
                                }
                            }
                            if (!pName && pPhone) pName = '+' + pPhone;

                            if (pName) {
                                if (pId) participantMap[pId] = pName;
                                if (pUser) participantMap[pUser] = pName;
                                if (pPhone) participantMap[pPhone] = pName;
                            }
                        }
                    }
                } catch (e) {}

                try {
                    if (window.Store && window.Store.Contact) {
                        const allContacts = window.Store.Contact.getModelsArray ? window.Store.Contact.getModelsArray() : (window.Store.Contact._models || []);
                        for (const c of allContacts) {
                            const cName = contactName(c);
                            if (cName && c.id) {
                                const cId = widStr(c.id);
                                const cUser = asStr(c.id.user);
                                // Do not overwrite a group-participant name, which is
                                // more specific than a global contact entry.
                                if (cId && !participantMap[cId]) participantMap[cId] = cName;
                                if (cUser && !participantMap[cUser]) participantMap[cUser] = cName;
                            }
                        }
                    }
                } catch (e) {}

                return msgs.map((m) => {
                    let authorWid = m.author ? (m.author._serialized || m.author.$1 || String(m.author)) : (m.id && m.id.participant ? (m.id.participant._serialized || m.id.participant.$1 || String(m.id.participant)) : (m.from ? (m.from._serialized || String(m.from)) : ''));
                    let authorUser = m.author && m.author.user ? m.author.user : (m.id && m.id.participant && m.id.participant.user ? m.id.participant.user : '');
                    
                    let authorName = asStr(participantMap[authorWid])
                        || (authorUser ? asStr(participantMap[authorUser]) : '');
                    if (!authorName && window.Store && window.Store.Contact) {
                        try {
                            authorName = contactName(window.Store.Contact.get(authorWid)
                                || (authorUser ? window.Store.Contact.get(authorUser) : null));
                        } catch (e) {}
                    }
                    if (!authorName) {
                        authorName = asStr(m.notifyName) || asStr(m._data && m._data.notifyName)
                            || (m.sender && contactName(m.sender)) || '';
                    }
                    // Resolve the sender's phone number so the client can show it
                    // when no name is known - an @lid on screen is meaningless.
                    let authorPhone = '';
                    const phoneWid = phoneWidFromLid(authorWid);
                    if (phoneWid) {
                        const phoneStr = widStr(phoneWid);
                        authorPhone = asStr(phoneWid.user) || (phoneStr ? phoneStr.split('@')[0] : '');
                        if (!authorName && window.Store && window.Store.Contact) {
                            try {
                                authorName = contactName(window.Store.Contact.get(phoneStr));
                            } catch (e) {}
                        }
                    } else if (authorWid && !authorWid.endsWith('@g.us')) {
                        const bare = authorWid.split('@')[0];
                        if (/^\d+$/.test(bare) && bare.length <= 15) authorPhone = bare;
                    }
                    authorName = authorName || null;

                    try {
                        const model = window.WWebJS.getMessageModel(m);
                        if (model) {
                            model.authorName = authorName || model.notifyName;
                            model.authorPhone = authorPhone;
                            return model;
                        }
                    } catch (e) {}

                    const mId = m.id ? (m.id._serialized || m.id.$1 || (typeof m.id === 'string' ? m.id : m.id.id)) : '';
                    return {
                        id: mId,
                        from: m.from ? (m.from._serialized || String(m.from)) : '',
                        to: m.to ? (m.to._serialized || String(m.to)) : '',
                        author: m.author ? (m.author._serialized || String(m.author)) : (m.id && m.id.participant ? (m.id.participant._serialized || String(m.id.participant)) : null),
                        authorName: authorName,
                        authorPhone: authorPhone,
                        body: m.body || (m.caption || ''),
                        type: m.type || 'chat',
                        timestamp: m.t || m.timestamp || Math.floor(Date.now() / 1000),
                        fromMe: Boolean(m.id && m.id.fromMe),
                        hasMedia: Boolean(m.type && m.type !== 'chat')
                    };
                }).filter(Boolean);
            } catch (err) {
                return [];
            }
        }, chatId, limit);

        const formatted = rawMessages.map(m => formatMessage(m)).filter(Boolean);
        res.json({ messages: formatted });
    } catch (e) {
        console.error(`[WhatsApp] Failed to get messages for ${req.params.chatId}:`, e);
        res.status(500).json({ error: e.message || 'Failed to get messages' });
    }
});

// Send a text message to chat
app.post('/api/chats/:chatId/messages', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const { body, quotedMessageId } = req.body;
        if (!body && !req.body.caption) {
            return res.status(400).json({ error: 'Message body is required' });
        }
        const options = {};
        if (quotedMessageId) {
            options.quotedMessageId = quotedMessageId;
        }

        const msg = await client.sendMessage(chatId, body, options);
        const formatted = formatMessage(msg);
        res.json({ success: true, message: formatted });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Send media (image, video, document, audio) to chat
app.post('/api/chats/:chatId/media', upload.single('file'), async (req, res) => {
    if (clientState !== 'READY' || !client) {
        if (req.file && fs.existsSync(req.file.path)) fs.unlink(req.file.path, () => {});
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    if (!req.file) {
        return res.status(400).json({ error: 'File is required' });
    }
    try {
        const { chatId } = req.params;
        const caption = req.body.caption || '';
        const fileBuffer = fs.readFileSync(req.file.path);
        const base64Data = fileBuffer.toString('base64');
        
        let mimetype = req.body.mimetype || req.file.mimetype;
        const originalName = req.body.filename || req.file.originalname || '';
        let ext = (originalName.includes('.') ? originalName.toLowerCase().split('.').pop() : '') || '';

        // Detect MIME-type and extension directly from buffer magic bytes
        if (fileBuffer.length >= 4) {
            if (fileBuffer[0] === 0x89 && fileBuffer[1] === 0x50 && fileBuffer[2] === 0x4E && fileBuffer[3] === 0x47) {
                mimetype = 'image/png';
                ext = 'png';
            } else if (fileBuffer[0] === 0xFF && fileBuffer[1] === 0xD8 && fileBuffer[2] === 0xFF) {
                mimetype = 'image/jpeg';
                ext = 'jpg';
            } else if (fileBuffer[0] === 0x47 && fileBuffer[1] === 0x49 && fileBuffer[2] === 0x46 && fileBuffer[3] === 0x38) {
                mimetype = 'image/gif';
                ext = 'gif';
            } else if (fileBuffer[0] === 0x52 && fileBuffer[1] === 0x49 && fileBuffer[2] === 0x46 && fileBuffer[3] === 0x46 && fileBuffer.toString('ascii', 8, 12) === 'WEBP') {
                mimetype = 'image/webp';
                ext = 'webp';
            } else if (fileBuffer[0] === 0x4F && fileBuffer[1] === 0x67 && fileBuffer[2] === 0x67 && fileBuffer[3] === 0x53) {
                mimetype = 'audio/ogg; codecs=opus';
                ext = 'ogg';
            } else if (fileBuffer[0] === 0x25 && fileBuffer[1] === 0x50 && fileBuffer[2] === 0x44 && fileBuffer[3] === 0x46) {
                mimetype = 'application/pdf';
                ext = 'pdf';
            }
        }

        if (!mimetype || mimetype === 'application/octet-stream' || mimetype === 'text/plain') {
            if (ext === 'png') mimetype = 'image/png';
            else if (ext === 'jpg' || ext === 'jpeg') mimetype = 'image/jpeg';
            else if (ext === 'webp') mimetype = 'image/webp';
            else if (ext === 'gif') mimetype = 'image/gif';
            else if (ext === 'ogg' || ext === 'opus') mimetype = 'audio/ogg; codecs=opus';
            else if (ext === 'mp3') mimetype = 'audio/mp3';
            else if (ext === 'wav') mimetype = 'audio/wav';
            else if (ext === 'mp4') mimetype = 'video/mp4';
            else if (ext === 'pdf') mimetype = 'application/pdf';
            else mimetype = 'image/png';
        }

        const isImage = mimetype.startsWith('image/') && mimetype !== 'image/webp';
        const isAudio = req.body.isAudio === 'true' || req.body.isAudio === true || req.body.sendAudioAsVoice === 'true' || req.body.sendAudioAsVoice === true || mimetype.startsWith('audio/');
        const isVideo = mimetype.startsWith('video/');
        const sendAsDoc = req.body.sendMediaAsDocument === 'true' || req.body.sendMediaAsDocument === true;

        const mediaFilename = req.body.filename || req.file.originalname || `media_${Date.now()}.${ext || (isImage ? 'png' : 'dat')}`;
        const media = new MessageMedia(mimetype, base64Data, mediaFilename);

        const options = { caption };
        if (isImage && !sendAsDoc) {
            options.sendMediaAsDocument = false;
        } else if (sendAsDoc) {
            options.sendMediaAsDocument = true;
        }
        if (isAudio) {
            options.sendAudioAsVoice = req.body.sendAudioAsVoice === 'true' || req.body.sendAudioAsVoice === true || req.body.isAudio === 'true' || req.body.isAudio === true;
        }
        if (req.body.quotedMessageId) {
            options.quotedMessageId = req.body.quotedMessageId;
        }

        const msg = await client.sendMessage(chatId, media, options);
        fs.unlink(req.file.path, () => {});
        const formatted = formatMessage(msg);
        res.json({ success: true, message: formatted });
    } catch (e) {
        if (req.file && fs.existsSync(req.file.path)) {
            fs.unlink(req.file.path, () => {});
        }
        res.status(500).json({ error: e.message });
    }
});

// Forward a message to another chat
app.post('/api/messages/:messageId/forward', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { messageId } = req.params;
        const { targetChatId } = req.body;
        if (!targetChatId) {
            return res.status(400).json({ error: 'targetChatId is required' });
        }
        const msg = await client.getMessageById(messageId);
        if (!msg) {
            return res.status(404).json({ error: 'Message not found' });
        }
        await msg.forward(targetChatId);
        res.json({ success: true });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Send a sticker to chat (sendMediaAsSticker: true)
app.post('/api/chats/:chatId/stickers', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const { base64Data, mimetype = 'image/webp' } = req.body;
        if (!base64Data) {
            return res.status(400).json({ error: 'base64Data is required' });
        }
        const cleanBase64 = base64Data.includes(',') ? base64Data.split(',')[1] : base64Data;
        const media = new MessageMedia(mimetype, cleanBase64, 'sticker.webp');
        const msg = await client.sendMessage(chatId, media, { sendMediaAsSticker: true });
        const formatted = formatMessage(msg);
        res.json({ success: true, message: formatted });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Fetch synced stickers (recent and favorite/starred) from linked WhatsApp session
app.get('/api/stickers', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const stickers = await client.pupPage.evaluate(async () => {
            const results = [];

            async function toB64(url) {
                if (!url) return null;
                try {
                    const r = await fetch(url);
                    const b = await r.blob();
                    return new Promise((resolve) => {
                        const reader = new FileReader();
                        reader.onloadend = () => resolve(reader.result);
                        reader.readAsDataURL(b);
                    });
                } catch (e) {
                    return null;
                }
            }

            try {
                // 1. Starred / Favorite stickers
                const favCollection = window.Store?.FavoriteSticker || window.Store?.StickerCollection;
                if (favCollection) {
                    const favs = favCollection.getModelsArray ? favCollection.getModelsArray() : (favCollection._models || []);
                    for (const s of favs) {
                        const sId = s.id ? (s.id._serialized || String(s.id)) : `fav_${results.length}`;
                        const mediaUrl = s.mediaData?.renderableUrl || s.url || s.deprecatedMms3Url || null;
                        const b64 = await toB64(mediaUrl);
                        results.push({
                            id: sId,
                            url: mediaUrl,
                            base64Data: b64,
                            mimetype: s.mimetype || 'image/webp',
                            isStarred: true
                        });
                    }
                }

                // 2. Recent stickers
                const recentCollection = window.Store?.RecentSticker;
                if (recentCollection) {
                    const recents = recentCollection.getModelsArray ? recentCollection.getModelsArray() : (recentCollection._models || []);
                    for (const s of recents) {
                        const sId = s.id ? (s.id._serialized || String(s.id)) : `rec_${results.length}`;
                        if (!results.find(r => r.id === sId)) {
                            const mediaUrl = s.mediaData?.renderableUrl || s.url || s.deprecatedMms3Url || null;
                            const b64 = await toB64(mediaUrl);
                            results.push({
                                id: sId,
                                url: mediaUrl,
                                base64Data: b64,
                                mimetype: s.mimetype || 'image/webp',
                                isStarred: false
                            });
                        }
                    }
                }
            } catch (e) {}
            return results;
        });
        res.json({ stickers: stickers || [] });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Star a sticker message
app.post('/api/messages/:messageId/star-sticker', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { messageId } = req.params;
        const result = await client.pupPage.evaluate(async (msgId) => {
            try {
                let msg = window.Store?.Msg?.get(msgId);
                if (msg) {
                    if (window.Store?.FavoriteSticker?.sendStarStickers) {
                        await window.Store.FavoriteSticker.sendStarStickers([msg]);
                        return true;
                    }
                }
            } catch (e) {}
            return false;
        }, messageId);
        res.json({ success: true, starred: result });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Delete a message (permanently for everyone or for me only)
app.post('/api/messages/:messageId/delete', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { messageId } = req.params;
        const everyone = req.body && typeof req.body.everyone !== 'undefined' ? Boolean(req.body.everyone) : false;

        const result = await client.pupPage.evaluate(async (msgId, everyone) => {
            try {
                const collections = (window.require ? window.require('WAWebCollections') : null) || window.Store || {};
                const MsgColl = collections.Msg || window.Store?.Msg;
                const ChatColl = collections.Chat || window.Store?.Chat;

                let msg = MsgColl ? MsgColl.get(msgId) : null;
                if (!msg && MsgColl && typeof MsgColl.getMessagesById === 'function') {
                    const fetched = await MsgColl.getMessagesById([msgId]);
                    msg = fetched?.messages?.[0] || fetched?.[0];
                }

                if (!msg) {
                    return { success: false, error: 'Message not found' };
                }

                const remoteWid = msg.id?.remote || (msg.chat && msg.chat.id) || (msg.to ? msg.to : msg.from);
                let chat = ChatColl ? (ChatColl.get(remoteWid) || (typeof ChatColl.find === 'function' ? await ChatColl.find(remoteWid) : null)) : null;

                if (!chat && window.WWebJS && typeof window.WWebJS.getChat === 'function') {
                    try {
                        const targetChatId = typeof remoteWid === 'string' ? remoteWid : (remoteWid?._serialized || remoteWid?.$1);
                        chat = await window.WWebJS.getChat(targetChatId, { getAsModel: false });
                    } catch (e) {}
                }

                if (!chat) {
                    return { success: false, error: 'Chat not found' };
                }

                const cap = window.require ? window.require('WAWebMsgActionCapability') : null;
                const canRevoke = (cap && (
                    (typeof cap.canSenderRevokeMsg === 'function' && cap.canSenderRevokeMsg(msg)) ||
                    (typeof cap.canAdminRevokeMsg === 'function' && cap.canAdminRevokeMsg(msg))
                )) || Boolean(msg.id && msg.id.fromMe);

                const waCmd = window.require ? window.require('WAWebCmd') : null;
                const Cmd = waCmd?.Cmd || waCmd || window.Store?.Cmd;

                if (everyone) {
                    if (!canRevoke) {
                        return { success: false, error: 'You cannot delete this message for everyone.' };
                    }
                    if (Cmd && typeof Cmd.sendRevokeMsgs === 'function') {
                        try {
                            await Cmd.sendRevokeMsgs(chat, { list: [msg], type: 'message' }, { clearMedia: true });
                        } catch (err1) {
                            await Cmd.sendRevokeMsgs(chat, [msg], { clearMedia: true, type: msg.id.fromMe ? 'Sender' : 'Admin' });
                        }
                    } else if (window.Store?.SendMsg && typeof window.Store.SendMsg.sendRevokeMsgs === 'function') {
                        await window.Store.SendMsg.sendRevokeMsgs(chat, [msg]);
                    } else {
                        return { success: false, error: 'Revoke command not available in WhatsApp Web' };
                    }
                    return { success: true, messageId: msgId, chatId: typeof remoteWid === 'string' ? remoteWid : (remoteWid?._serialized || null), everyone: true };
                } else {
                    if (Cmd && typeof Cmd.sendDeleteMsgs === 'function') {
                        try {
                            await Cmd.sendDeleteMsgs(chat, { list: [msg], type: 'message' }, true);
                        } catch (err2) {
                            await Cmd.sendDeleteMsgs(chat, [msg], true);
                        }
                    } else if (window.Store?.SendMsg && typeof window.Store.SendMsg.sendDeleteMsgs === 'function') {
                        await window.Store.SendMsg.sendDeleteMsgs(chat, [msg]);
                    } else {
                        return { success: false, error: 'Delete command not available in WhatsApp Web' };
                    }
                    return { success: true, messageId: msgId, chatId: typeof remoteWid === 'string' ? remoteWid : (remoteWid?._serialized || null), everyone: false };
                }
            } catch (err) {
                return { success: false, error: err.message || String(err) };
            }
        }, messageId, everyone);

        if (!result || !result.success) {
            return res.status(400).json({ error: result?.error || 'Failed to delete message' });
        }

        broadcast('message_deleted', {
            messageId: result.messageId || messageId,
            chatId: result.chatId || null,
            everyone: Boolean(everyone)
        });

        res.json({
            success: true,
            messageId: result.messageId || messageId,
            chatId: result.chatId || null,
            everyone: Boolean(everyone)
        });
    } catch (e) {
        console.error(`[WhatsApp] Failed to delete message ${req.params.messageId}:`, e);
        res.status(500).json({ error: e.message || 'Failed to delete message' });
    }
});

// Also support DELETE /api/messages/:messageId
app.delete('/api/messages/:messageId', async (req, res) => {
    req.url = `/api/messages/${encodeURIComponent(req.params.messageId)}/delete`;
    if (req.query && req.query.everyone) {
        req.body = req.body || {};
        req.body.everyone = req.query.everyone === 'true' || req.query.everyone === '1';
    }
    return app._router.handle(req, res);
});

// Download media for a specific message
app.get('/api/messages/:messageId/media', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { messageId } = req.params;

        const mediaResult = await client.pupPage.evaluate(async (msgId) => {
            try {
                let msg = null;
                if (window.Store && window.Store.Msg) {
                    msg = window.Store.Msg.get(msgId);
                }
                if (!msg && window.require) {
                    try {
                        const collections = window.require('WAWebCollections');
                        if (collections && collections.Msg) {
                            msg = collections.Msg.get(msgId) || (await collections.Msg.getMessagesById([msgId]))?.messages?.[0];
                        }
                    } catch (e) {}
                }
                if (!msg && window.Store && window.Store.Chat) {
                    const allChats = window.Store.Chat.getModelsArray ? window.Store.Chat.getModelsArray() : (window.Store.Chat._models || []);
                    for (const c of allChats) {
                        if (c.msgs) {
                            const found = (c.msgs.get ? c.msgs.get(msgId) : null) || 
                                          (c.msgs.getModelsArray ? c.msgs.getModelsArray().find(m => m.id && (m.id._serialized === msgId || m.id.$1 === msgId || m.id.id === msgId)) : null);
                            if (found) { msg = found; break; }
                        }
                    }
                }

                if (!msg) return null;

                // Check if inline base64 body
                if (msg.body && (msg.body.startsWith('data:image/') || msg.body.startsWith('data:application/'))) {
                    const parts = msg.body.split(',');
                    const mime = parts[0].split(':')[1].split(';')[0];
                    return {
                        data: parts[1],
                        mimetype: mime,
                        filename: msg.filename || 'media'
                    };
                }

                if (msg.mediaData && msg.mediaData.mediaStage !== 'RESOLVED' && msg.downloadMedia) {
                    try {
                        await msg.downloadMedia({ downloadEvenIfExpensive: true, rmrReason: 1 });
                    } catch (e) {}
                }

                let decrypted = null;
                if (window.require) {
                    try {
                        const dlManager = window.require('WAWebDownloadManager')?.downloadManager;
                        if (dlManager && dlManager.downloadAndMaybeDecrypt) {
                            const mockQpl = { addAnnotations: () => mockQpl, addPoint: () => mockQpl };
                            decrypted = await dlManager.downloadAndMaybeDecrypt({
                                directPath: msg.directPath,
                                encFilehash: msg.encFilehash,
                                filehash: msg.filehash,
                                mediaKey: msg.mediaKey,
                                mediaKeyTimestamp: msg.mediaKeyTimestamp,
                                type: msg.type,
                                signal: new AbortController().signal,
                                downloadQpl: mockQpl,
                            });
                        }
                    } catch (e) {}
                }

                if (decrypted) {
                    const data = await window.WWebJS.arrayBufferToBase64Async(decrypted);
                    return {
                        data,
                        mimetype: msg.mimetype || (msg.mediaData && msg.mediaData.mimetype) || (msg.type === 'sticker' ? 'image/webp' : 'image/jpeg'),
                        filename: msg.filename || (msg.mediaData && msg.mediaData.filename)
                    };
                }

                // If preview thumbnail exists, fallback to preview
                if (msg.mediaData && msg.mediaData.preview) {
                    const prev = msg.mediaData.preview;
                    let prevData = typeof prev === 'string' ? prev : (prev._b64 || prev.b64 || null);
                    if (prevData) {
                        if (prevData.startsWith('data:')) {
                            prevData = prevData.split(',')[1];
                        }
                        return {
                            data: prevData,
                            mimetype: 'image/jpeg',
                            filename: 'preview.jpg'
                        };
                    }
                }

                if (msg.mediaData && msg.mediaData.renderableUrl) {
                    return {
                        url: msg.mediaData.renderableUrl,
                        mimetype: msg.mimetype || msg.mediaData.mimetype || 'image/jpeg',
                        filename: msg.filename || msg.mediaData.filename
                    };
                }

                return null;
            } catch (e) {
                return null;
            }
        }, messageId);

        if (!mediaResult) {
            // Fallback to library
            try {
                const msg = await client.getMessageById(messageId);
                if (msg && msg.hasMedia) {
                    const libMedia = await msg.downloadMedia();
                    if (libMedia && libMedia.data) {
                        const buffer = Buffer.from(libMedia.data, 'base64');
                        res.setHeader('Content-Type', libMedia.mimetype || 'application/octet-stream');
                        return res.send(buffer);
                    }
                }
            } catch (e) {}
            return res.status(404).json({ error: 'Failed to download media' });
        }

        if (mediaResult.data) {
            const buffer = Buffer.from(mediaResult.data, 'base64');
            res.setHeader('Content-Type', mediaResult.mimetype || 'application/octet-stream');
            if (mediaResult.filename) {
                res.setHeader('Content-Disposition', `inline; filename="${encodeURIComponent(mediaResult.filename)}"`);
            }
            return res.send(buffer);
        }

        if (mediaResult.url) {
            return res.redirect(mediaResult.url);
        }

        res.status(404).json({ error: 'Media not found' });
    } catch (e) {
        console.error(`[WhatsApp] Failed to get media for ${req.params.messageId}:`, e);
        res.status(500).json({ error: e.message || 'Failed to get media' });
    }
});

// Mark chat as read / seen
app.post('/api/chats/:chatId/seen', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const chat = await client.getChatById(chatId);
        if (chat) {
            await chat.sendSeen();
        }
        res.json({ success: true });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Mute a chat
app.post('/api/chats/:chatId/mute', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const { duration, unmuteDate: reqUnmuteDate } = req.body || {};

        let unmuteDate = null;
        let expirationTs = -1;
        if (duration && typeof duration === 'number' && duration > 0) {
            unmuteDate = new Date(Date.now() + duration * 1000);
            expirationTs = Math.floor(unmuteDate.getTime() / 1000);
        } else if (reqUnmuteDate) {
            const rawTs = typeof reqUnmuteDate === 'number' ? reqUnmuteDate : new Date(reqUnmuteDate).getTime();
            const secTs = rawTs > 10000000000 ? Math.floor(rawTs / 1000) : rawTs;
            unmuteDate = new Date(secTs * 1000);
            expirationTs = secTs;
        }

        let result = null;
        try {
            const chat = await client.getChatById(chatId);
            if (chat) {
                result = await chat.mute(unmuteDate);
            }
        } catch (err) {
            console.warn(`[WhatsApp] chat.mute fallback for ${chatId}:`, err.message);
        }

        if (!result) {
            result = await client._muteUnmuteChat(chatId, 'MUTE', expirationTs);
        }

        const finalExpiration = result && typeof result.muteExpiration !== 'undefined' ? result.muteExpiration : expirationTs;

        broadcast('chat_mute_change', {
            chatId: chatId,
            isMuted: true,
            muteExpiration: finalExpiration
        });

        res.json({
            success: true,
            chatId: chatId,
            isMuted: true,
            muteExpiration: finalExpiration
        });
    } catch (e) {
        console.error(`[WhatsApp] Failed to mute chat ${req.params.chatId}:`, e);
        res.status(500).json({ error: e.message || 'Failed to mute chat' });
    }
});

// Unmute a chat
app.post('/api/chats/:chatId/unmute', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        let result = null;
        try {
            const chat = await client.getChatById(chatId);
            if (chat) {
                result = await chat.unmute();
            }
        } catch (err) {
            console.warn(`[WhatsApp] chat.unmute fallback for ${chatId}:`, err.message);
        }

        if (!result) {
            result = await client._muteUnmuteChat(chatId, 'UNMUTE');
        }

        broadcast('chat_mute_change', {
            chatId: chatId,
            isMuted: false,
            muteExpiration: 0
        });

        res.json({
            success: true,
            chatId: chatId,
            isMuted: false,
            muteExpiration: 0
        });
    } catch (e) {
        console.error(`[WhatsApp] Failed to unmute chat ${req.params.chatId}:`, e);
        res.status(500).json({ error: e.message || 'Failed to unmute chat' });
    }
});

const avatarCache = new Map(); // targetId -> { url: string, buffer: Buffer, at: number }
const AVATAR_TTL_MS = 60 * 60 * 1000; // 1 hour

// Helper to get profile picture URL reliably for contacts, groups, lids, etc.
async function getProfilePicUrlRobust(targetId) {
    if (!targetId) return null;

    const cached = avatarCache.get(targetId);
    if (cached && cached.url && (Date.now() - cached.at < AVATAR_TTL_MS)) {
        return cached.url;
    }

    if (!client || !client.pupPage || clientState !== 'READY') {
        return null;
    }

    try {
        const picUrl = await client.pupPage.evaluate(async (target) => {
            if (!target) return null;

            const widFactory = window.require ? window.require('WAWebWidFactory') : null;
            let wid = null;
            try {
                if (widFactory && widFactory.createWid) {
                    wid = widFactory.createWid(target);
                }
            } catch (e) {}

            // Map @lid identifier back to phone wid if applicable
            let phoneWid = null;
            if (target.endsWith('@lid')) {
                try {
                    const contactApi = window.require ? window.require('WAWebApiContact') : null;
                    if (contactApi && contactApi.getPhoneNumber && wid) {
                        phoneWid = contactApi.getPhoneNumber(wid) || null;
                    }
                } catch (e) {}
            }

            const extractUrl = (obj) => {
                if (!obj) return null;
                if (typeof obj === 'string' && obj.startsWith('http')) return obj;
                const candidates = [
                    obj.eurl,
                    obj.imgFull,
                    obj.img,
                    obj.raw,
                    obj.attributes?.eurl,
                    obj.attributes?.imgFull,
                    obj.attributes?.img,
                    obj.attributes?.raw,
                    obj.preview
                ];
                for (const c of candidates) {
                    if (typeof c === 'string' && c.startsWith('http')) return c;
                }
                return null;
            };

            const collections = (window.require ? window.require('WAWebCollections') : null) || window.Store || {};
            const ProfilePicThumb = collections.ProfilePicThumb || window.Store?.ProfilePicThumb;
            const ContactColl = collections.Contact || window.Store?.Contact;
            const ChatColl = collections.Chat || window.Store?.Chat;

            // 1. Check ProfilePicThumb collection
            if (ProfilePicThumb) {
                let ppt = null;
                if (wid) {
                    try { ppt = ProfilePicThumb.get(wid) || (typeof ProfilePicThumb.find === 'function' ? await ProfilePicThumb.find(wid) : null); } catch (e) {}
                }
                if (!ppt && phoneWid) {
                    try { ppt = ProfilePicThumb.get(phoneWid) || (typeof ProfilePicThumb.find === 'function' ? await ProfilePicThumb.find(phoneWid) : null); } catch (e) {}
                }
                if (!ppt) {
                    try { ppt = ProfilePicThumb.get(target); } catch (e) {}
                }
                const url = extractUrl(ppt);
                if (url) return url;
            }

            // 2. Check Contact / Chat models
            const contact = (ContactColl && wid ? ContactColl.get(wid) : null) ||
                            (ContactColl && phoneWid ? ContactColl.get(phoneWid) : null) ||
                            (ContactColl ? ContactColl.get(target) : null);

            const chat = (ChatColl && wid ? ChatColl.get(wid) : null) ||
                         (ChatColl && phoneWid ? ChatColl.get(phoneWid) : null) ||
                         (ChatColl ? ChatColl.get(target) : null);

            const thumbObj = (contact && (contact.profilePicThumbObj || contact.profilePicThumb)) ||
                             (chat && (chat.profilePicThumbObj || chat.profilePicThumb || (chat.contact && (chat.contact.profilePicThumbObj || chat.contact.profilePicThumb))));
            const url2 = extractUrl(thumbObj);
            if (url2) return url2;

            // 3. For groups: WAWebGroupProfilePicThumbBridge or group metadata
            if (target.endsWith('@g.us')) {
                try {
                    const groupBridge = window.require ? window.require('WAWebGroupProfilePicThumbBridge') : null;
                    if (groupBridge && groupBridge.requestProfilePicFromServer && wid) {
                        const res = await groupBridge.requestProfilePicFromServer(wid);
                        const url = extractUrl(res);
                        if (url) return url;
                    }
                } catch (e) {}

                try {
                    const gm = chat?.groupMetadata || (window.Store && window.Store.GroupMetadata && window.Store.GroupMetadata.get(target));
                    if (gm && gm.picture) {
                        const url = extractUrl(gm.picture);
                        if (url) return url;
                    }
                } catch (e) {}
            }

            // 4. For contacts: WAWebContactProfilePicThumbBridge
            try {
                const contactBridge = window.require ? (window.require('WAWebContactProfilePicThumbBridge') || window.require('WAWebProfilePicThumbBridge')) : null;
                if (contactBridge && contactBridge.requestProfilePicFromServer) {
                    const targetObj = chat || contact || (wid ? { id: wid } : null);
                    if (targetObj) {
                        const res = await contactBridge.requestProfilePicFromServer(targetObj);
                        const url = extractUrl(res);
                        if (url) return url;
                    }
                }
            } catch (e) {}

            return null;
        }, targetId);

        if (picUrl) {
            avatarCache.set(targetId, { url: picUrl, buffer: cached?.buffer || null, at: Date.now() });
            return picUrl;
        }

        // 5. Fallback to client.getProfilePicUrl
        try {
            const fallback = await client.getProfilePicUrl(targetId);
            if (fallback && typeof fallback === 'string' && fallback.startsWith('http')) {
                avatarCache.set(targetId, { url: fallback, buffer: cached?.buffer || null, at: Date.now() });
                return fallback;
            }
        } catch (e) {}

        return null;
    } catch (err) {
        console.warn(`[WhatsApp] Failed to resolve profile pic for ${targetId}:`, err.message);
        return null;
    }
}

// Clear server avatar cache
app.post('/api/chats/clear-avatar-cache', (req, res) => {
    avatarCache.clear();
    res.json({ success: true, message: 'Avatar cache cleared' });
});

// Get contact / user profile picture
app.get('/api/contacts/:contactId/picture', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { contactId } = req.params;
        const picUrl = await getProfilePicUrlRobust(contactId);
        if (!picUrl) {
            return res.status(404).json({ error: 'No profile picture' });
        }
        res.json({ url: picUrl });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Get chat profile picture
app.get('/api/chats/:chatId/profile-pic', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).json({ error: 'WhatsApp client is not ready' });
    }
    try {
        const { chatId } = req.params;
        const picUrl = await getProfilePicUrlRobust(chatId);
        if (!picUrl) {
            return res.status(404).json({ error: 'No profile picture' });
        }
        res.json({ url: picUrl });
    } catch (e) {
        res.status(500).json({ error: e.message });
    }
});

// Stream chat avatar binary JPEG directly
app.get('/api/chats/:chatId/avatar', async (req, res) => {
    if (clientState !== 'READY' || !client) {
        return res.status(503).send('WhatsApp client is not ready');
    }
    try {
        const { chatId } = req.params;

        const cached = avatarCache.get(chatId);
        if (cached && cached.buffer && (Date.now() - cached.at < AVATAR_TTL_MS)) {
            res.set('Content-Type', 'image/jpeg');
            res.set('Cache-Control', 'public, max-age=86400');
            return res.send(cached.buffer);
        }

        const picUrl = await getProfilePicUrlRobust(chatId);

        if (!picUrl) {
            return res.status(404).send('No profile picture');
        }

        // Try direct Node fetch first (handles CDN tokens & cross-origin cleanly)
        try {
            const nodeResp = await fetch(picUrl, {
                headers: {
                    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8'
                }
            });
            if (nodeResp.ok) {
                const arrayBuf = await nodeResp.arrayBuffer();
                if (arrayBuf && arrayBuf.byteLength > 100) {
                    const buf = Buffer.from(arrayBuf);
                    avatarCache.set(chatId, { url: picUrl, buffer: buf, at: Date.now() });
                    res.set('Content-Type', 'image/jpeg');
                    res.set('Cache-Control', 'public, max-age=86400');
                    return res.send(buf);
                }
            }
        } catch (fetchErr) {}

        // Fallback: fetch inside page context
        try {
            const b64 = await client.pupPage.evaluate(async (url) => {
                try {
                    const response = await fetch(url);
                    if (!response.ok) return null;
                    const blob = await response.blob();
                    return new Promise((resolve) => {
                        const reader = new FileReader();
                        reader.onloadend = () => resolve(reader.result);
                        reader.readAsDataURL(blob);
                    });
                } catch (e) {
                    return null;
                }
            }, picUrl);

            if (b64 && b64.includes('base64,')) {
                const buffer = Buffer.from(b64.split('base64,')[1], 'base64');
                avatarCache.set(chatId, { url: picUrl, buffer: buffer, at: Date.now() });
                res.set('Content-Type', 'image/jpeg');
                res.set('Cache-Control', 'public, max-age=86400');
                return res.send(buffer);
            }
        } catch (evalErr) {}

        res.status(404).send('Could not fetch avatar data');
    } catch (e) {
        console.error(`[WhatsApp] Avatar error for ${req.params.chatId}:`, e);
        res.status(500).send(e.message);
    }
});

// Start Express HTTP and WS Server
server.listen(PORT, HOST, () => {
    console.log(`=========================================`);
    console.log(` WhatsQT WhatsApp Server`);
    console.log(` Running on: http://${HOST}:${PORT}`);
    console.log(` WebSocket on: ws://${HOST}:${PORT}`);
    console.log(`=========================================`);
    initWhatsAppClient();
});
