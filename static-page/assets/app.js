/**
 * Rafiq - the page.
 *
 * Wires the composer to the model, streams the reply into the bubble, keeps
 * the conversation in memory and folds old turns into a summary once the log
 * gets long. No storage, no cookies, no analytics.
 */

import { Conversation, summaryRequest } from './memory.js';
import { buildSystemPrompt, computeHint, styleProfile } from './persona.js';
import { complete, streamChat } from './llm.js';

const TIMEZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Africa/Cairo';

const EXAMPLES = [
  'ازيك؟ عايز حد يتكلم معايا شوية',
  'اشرحلي الـ transformer كأني عايز أفهمها بجد مش حفظ',
  'I have two job offers and I keep flip-flopping. Help me think.',
  'اكتبلي رسالة اعتذار لصاحبي من غير ما تبقى رسمية أوي'
];

const chat = document.getElementById('chat');
const empty = document.getElementById('empty');
const chips = document.getElementById('chips');
const form = document.getElementById('composer');
const input = document.getElementById('input');
const sendBtn = document.getElementById('send');
const mirrorBox = document.getElementById('mirror');
const statusEl = document.getElementById('status');
const newChatBtn = document.getElementById('newChat');

const conversation = new Conversation();
let busy = false;

/* ---------------------------------------------------------------- render */

function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

/** A deliberately small markdown subset: fences, inline code, bold, italics, lists. */
function renderMarkdown(text) {
  const blocks = [];
  let source = escapeHtml(text).replace(/```(\w*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(`<pre><code>${code.replace(/\n$/, '')}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });

  source = source
    .replace(/`([^`\n]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s).,!?]|$)/g, '$1<em>$2</em>');

  const lines = source.split('\n');
  const html = [];
  let list = null;
  for (const line of lines) {
    const bullet = line.match(/^\s*[-*]\s+(.*)$/);
    const numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (bullet || numbered) {
      const tag = bullet ? 'ul' : 'ol';
      if (list !== tag) { if (list) html.push(`</${list}>`); html.push(`<${tag}>`); list = tag; }
      html.push(`<li>${(bullet || numbered)[1]}</li>`);
      continue;
    }
    if (list) { html.push(`</${list}>`); list = null; }
    if (!line.trim()) continue;
    html.push(`<p>${line}</p>`);
  }
  if (list) html.push(`</${list}>`);

  let out = html.join('');
  blocks.forEach((block, i) => { out = out.replace(`<p>\u0000${i}\u0000</p>`, block).replace(`\u0000${i}\u0000`, block); });
  return out;
}

function bubble(role) {
  const row = document.createElement('div');
  row.className = `msg ${role === 'user' ? 'me' : 'bot'}`;
  const body = document.createElement('div');
  body.className = 'bubble';
  body.setAttribute('dir', 'auto');
  row.appendChild(body);
  chat.appendChild(row);
  return body;
}

function scrollToEnd() {
  chat.scrollTop = chat.scrollHeight;
}

/* ------------------------------------------------------------------ chat */

function setBusy(value) {
  busy = value;
  sendBtn.disabled = value;
  statusEl.textContent = value ? 'thinking…' : 'ready';
}

async function ask(text) {
  if (busy) return;
  const message = text.trim();
  if (!message) return;

  if (empty && empty.parentNode) empty.remove();
  input.value = '';
  autosize();
  setBusy(true);

  bubble('user').textContent = message;
  scrollToEnd();

  const replyEl = bubble('assistant');
  replyEl.innerHTML = '<span class="dots"><span></span><span></span><span></span></span>';
  scrollToEnd();

  conversation.addUser(message);
  const profile = mirrorBox.checked ? styleProfile(conversation.userMessages()) : null;
  const system = buildSystemPrompt(profile);
  const hint = computeHint(message, TIMEZONE);

  let text_ = '';
  let source = null;
  try {
    for await (const delta of streamChat(conversation.payload(system, hint), {
      onSource: (found) => { source = found; }
    })) {
      text_ += delta;
      replyEl.innerHTML = renderMarkdown(text_);
      scrollToEnd();
    }
    if (!text_) throw new Error('empty');
  } catch (error) {
    replyEl.textContent = 'I lost the line for a second there. Say that again and I will pick it straight back up.';
    setBusy(false);
    return;
  }

  if (source && source.url) {
    const link = document.createElement('a');
    link.className = 'src';
    link.href = source.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = source.title ? `\u0627\u0644\u0645\u0635\u062f\u0631: ${source.title}` : '\u0627\u0644\u0645\u0635\u062f\u0631';
    link.style.cssText = 'display:inline-flex;align-items:center;gap:6px;margin-top:8px;' +
      'padding:6px 12px;border-radius:999px;border:1px solid #d9d4f5;background:#f6f4ff;' +
      'color:#4b3fb5;font-size:13px;text-decoration:none;max-width:100%;overflow:hidden;' +
      'text-overflow:ellipsis;white-space:nowrap';
    replyEl.appendChild(document.createElement('br'));
    replyEl.appendChild(link);
    scrollToEnd();
  }

  conversation.addAssistant(text_);
  setBusy(false);
  scrollToEnd();

  if (conversation.needsCompression()) {
    const older = conversation.takeForSummary();
    try {
      const summary = await complete(summaryRequest(older));
      conversation.applySummary(summary);
    } catch (_) { /* a missed summary is not worth interrupting the chat for */ }
  }
}

function autosize() {
  input.style.height = 'auto';
  input.style.height = `${Math.min(input.scrollHeight, 160)}px`;
}

/* --------------------------------------------------------------- events */

form.addEventListener('submit', (event) => {
  event.preventDefault();
  ask(input.value);
});

input.addEventListener('input', autosize);
input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    ask(input.value);
  }
});

newChatBtn.addEventListener('click', () => {
  conversation.reset();
  chat.querySelectorAll('.msg').forEach((node) => node.remove());
  if (!chat.querySelector('#empty')) chat.appendChild(empty);
  input.focus();
});

for (const example of EXAMPLES) {
  const chip = document.createElement('button');
  chip.type = 'button';
  chip.className = 'chip';
  chip.textContent = example;
  chip.addEventListener('click', () => ask(example));
  chips.appendChild(chip);
}

input.focus();
