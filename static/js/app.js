(() => {
  'use strict';

  const els = {
    app: document.getElementById('app'),
    overlay: document.getElementById('sidebarOverlay'),
    menuBtn: document.getElementById('menuBtn'),
    newChatBtn: document.getElementById('newChatBtn'),
    importProblemBtn: document.getElementById('importProblemBtn'),
    problemFileInput: document.getElementById('problemFileInput'),
    previewProblemsBtn: document.getElementById('previewProblemsBtn'),
    problemModal: document.getElementById('problemModal'),
    problemCloseBtn: document.getElementById('problemCloseBtn'),
    problemTitle: document.getElementById('problemTitle'),
    problemChapterSelect: document.getElementById('problemChapterSelect'),
    problemKpFilter: document.getElementById('problemKpFilter'),
    problemKpSummary: document.getElementById('problemKpSummary'),
    problemKpOptions: document.getElementById('problemKpOptions'),
    problemTypeSelect: document.getElementById('problemTypeSelect'),
    problemDifficultySelect: document.getElementById('problemDifficultySelect'),
    problemSearchInput: document.getElementById('problemSearchInput'),
    problemAddBtn: document.getElementById('problemAddBtn'),
    problemAddModal: document.getElementById('problemAddModal'),
    problemAddCloseBtn: document.getElementById('problemAddCloseBtn'),
    problemAddForm: document.getElementById('problemAddForm'),
    problemAddKps: document.getElementById('problemAddKps'),
    problemAddType: document.getElementById('problemAddType'),
    problemAddDifficulty: document.getElementById('problemAddDifficulty'),
    problemAddPrompt: document.getElementById('problemAddPrompt'),
    problemAddOptions: document.getElementById('problemAddOptions'),
    problemAddAnswer: document.getElementById('problemAddAnswer'),
    problemAddAnalysis: document.getElementById('problemAddAnalysis'),
    problemAddError: document.getElementById('problemAddError'),
    problemAddSubmit: document.getElementById('problemAddSubmit'),
    problemMeta: document.getElementById('problemMeta'),
    problemList: document.getElementById('problemList'),
    resetStateBtn: document.getElementById('resetStateBtn'),
    conversationList: document.getElementById('conversationList'),
    welcome: document.getElementById('welcome'),
    messages: document.getElementById('messages'),
    chatScroll: document.getElementById('chatScroll'),
    chatForm: document.getElementById('chatForm'),
    input: document.getElementById('messageInput'),
    sendBtn: document.getElementById('sendBtn'),
    attachBtn: document.getElementById('attachBtn'),
    fileInput: document.getElementById('fileInput'),
    attachments: document.getElementById('attachments'),
    outline: document.getElementById('outline'),
    importModal: document.getElementById('importModal'),
    importCloseBtn: document.getElementById('importCloseBtn'),
    importStatusText: document.getElementById('importStatusText'),
    importStream: document.getElementById('importStream'),
    importFooter: document.getElementById('importFooter'),
    toast: document.getElementById('toast'),
  };

  const state = {
    sending: false,
    importing: false,
    images: [],
    conversations: [],
    currentConversationId: null,
    outlineRows: [],
  };
  const MAX_IMAGES = 4;

  const COMPASS_SVG =
    '<svg viewBox="0 0 1024 1024" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
    '<path fill="currentColor" d="M554.666667 179.2 554.666667 128C554.666667 102.4 537.6 85.333333 512 85.333333L512 179.2C418.133333 196.266667 384 243.2 384 298.666667 384 332.8 396.8 362.666667 418.133333 384L170.666667 849.066667 170.666667 938.666667 264.533333 853.333333 494.933333 426.666667C499.2 426.666667 507.733333 426.666667 512 426.666667 584.533333 426.666667 640 371.2 640 298.666667 640 243.2 605.866667 196.266667 554.666667 179.2M550.4 320C541.866667 332.8 529.066667 341.333333 512 341.333333 486.4 341.333333 469.333333 324.266667 469.333333 298.666667 469.333333 290.133333 473.6 285.866667 473.6 277.333333 482.133333 264.533333 494.933333 256 512 256 537.6 256 554.666667 273.066667 554.666667 298.666667 554.666667 307.2 550.4 311.466667 550.4 320M853.333333 849.066667 853.333333 938.666667 853.333333 938.666667 759.466667 853.333333 571.733333 503.466667C601.6 494.933333 627.2 482.133333 648.533333 465.066667L853.333333 849.066667Z"/>' +
    '</svg>';

  function applyCompassIcons() {
    document.querySelectorAll('.brand-mark, .welcome-mark').forEach((el) => {
      el.innerHTML = COMPASS_SVG;
    });
  }

  function loadCurrentId() {
    try {
      return localStorage.getItem('prosta.currentConversation');
    } catch (err) {
      return null;
    }
  }

  function saveCurrentId(id) {
    try {
      if (id) localStorage.setItem('prosta.currentConversation', id);
      else localStorage.removeItem('prosta.currentConversation');
    } catch (err) {
      // ignore storage errors
    }
  }

  // ---------- Markdown + LaTeX ----------

  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }[ch]));
  }

  function renderMath(tex, display) {
    const raw = display ? `$$${tex}$$` : `$${tex}$`;
    if (!window.katex) return `<span>${escapeHtml(raw)}</span>`;
    try {
      return window.katex.renderToString(tex, { displayMode: display, throwOnError: false });
    } catch (err) {
      return `<span>${escapeHtml(raw)}</span>`;
    }
  }

  function renderMarkdown(text) {
    if (!window.marked) {
      return `<p style="white-space:pre-wrap">${escapeHtml(text)}</p>`;
    }
    const math = [];
    const store = (tex, display) => {
      const token = `@@MATH${math.length}@@`;
      math.push({ tex: tex.trim(), display });
      return token;
    };
    const src = text
      .replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => store(tex, true))
      .replace(/\\\[([\s\S]+?)\\\]/g, (_, tex) => store(tex, true))
      .replace(/\\\(([\s\S]+?)\\\)/g, (_, tex) => store(tex, false))
      .replace(/\$([^\n$]+?)\$/g, (_, tex) => store(tex, false));

    let html;
    try {
      html = window.marked.parse(src, { breaks: true, gfm: true });
    } catch (err) {
      html = `<p>${escapeHtml(src)}</p>`;
    }
    return html.replace(/@@MATH(\d+)@@/g, (_, i) => {
      const item = math[Number(i)];
      return item ? renderMath(item.tex, item.display) : '';
    });
  }

  // ---------- Toast ----------

  let toastTimer = null;
  function toast(message, duration = 2400) {
    els.toast.textContent = message;
    els.toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove('show'), duration);
  }

  function fileNameFromUrl(url) {
    try {
      const clean = (url || '').split('?')[0];
      return decodeURIComponent(clean.slice(clean.lastIndexOf('/') + 1));
    } catch (err) {
      return '附件';
    }
  }

  function isPdfUrl(url) {
    return /\.pdf($|\?)/i.test(url || '');
  }

  function isSupportedFile(file) {
    if (!file) return false;
    if (file.type.startsWith('image/') || file.type === 'application/pdf') return true;
    return /\.(png|jpe?g|webp|gif|bmp|pdf)$/i.test(file.name || '');
  }

  // ---------- Messages ----------

  function scrollToBottom() {
    els.chatScroll.scrollTop = els.chatScroll.scrollHeight;
  }

  let outlineRaf = null;

  function updateOutlineActive() {
    const rows = state.outlineRows || [];
    if (!rows.length || !els.outline) return;
    const containerTop = els.chatScroll.getBoundingClientRect().top;
    const atBottom =
      els.chatScroll.scrollHeight - els.chatScroll.scrollTop - els.chatScroll.clientHeight < 8;
    let activeIndex = 0;
    if (atBottom) {
      activeIndex = rows.length - 1;
    } else {
      rows.forEach((row, index) => {
        const offset = row.getBoundingClientRect().top - containerTop;
        if (offset <= 120) activeIndex = index;
      });
    }
    Array.from(els.outline.children).forEach((item, index) => {
      item.classList.toggle('active', index === activeIndex);
    });
  }

  function renderOutline() {
    if (!els.outline) return;
    const rows = Array.from(els.messages.querySelectorAll('.msg.user'));
    els.outline.innerHTML = '';
    state.outlineRows = rows;
    if (!rows.length) {
      els.outline.classList.remove('visible');
      return;
    }
    els.outline.classList.add('visible');
    rows.forEach((row) => {
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'outline-item';

      const tip = document.createElement('span');
      tip.className = 'outline-tip';
      const textEl = row.querySelector('.bubble-text');
      let label = textEl ? textEl.textContent.replace(/\s+/g, ' ').trim() : '';
      if (!label) {
        const fileLink = row.querySelector('.msg-file');
        label = fileLink ? fileLink.textContent.trim() : '图片';
      }
      tip.textContent = label.slice(0, 40) || '提问';

      const dot = document.createElement('span');
      dot.className = 'outline-dot';

      item.appendChild(tip);
      item.appendChild(dot);
      item.addEventListener('click', () => {
        const scrollRect = els.chatScroll.getBoundingClientRect();
        const rowRect = row.getBoundingClientRect();
        const target =
          els.chatScroll.scrollTop + rowRect.top - scrollRect.top - 12;
        els.chatScroll.scrollTo({ top: Math.max(0, target), behavior: 'smooth' });
      });
      els.outline.appendChild(item);
    });
    updateOutlineActive();
  }

  function hideWelcome() {
    els.welcome.classList.add('hidden');
  }

  function appendMessage(role, text, images = [], isError = false) {
    hideWelcome();
    const row = document.createElement('div');
    row.className = `msg ${role}`;

    if (role === 'user') {
      const bubble = document.createElement('div');
      bubble.className = 'msg-bubble';
      if (images.length) {
        const wrap = document.createElement('div');
        wrap.className = 'msg-images';
        images.forEach((url) => {
          if (isPdfUrl(url)) {
            const link = document.createElement('a');
            link.className = 'msg-file';
            link.href = url;
            link.target = '_blank';
            link.rel = 'noopener';
            link.textContent = `PDF · ${fileNameFromUrl(url)}`;
            wrap.appendChild(link);
          } else {
            const img = document.createElement('img');
            img.src = url;
            img.alt = '上传的图片';
            wrap.appendChild(img);
          }
        });
        bubble.appendChild(wrap);
      }
      if (text) {
        const span = document.createElement('div');
        span.className = 'bubble-text';
        span.textContent = text;
        bubble.appendChild(span);
      }
      row.appendChild(bubble);
    } else {
      const avatar = document.createElement('div');
      avatar.className = 'msg-avatar';
      avatar.innerHTML = COMPASS_SVG;

      const body = document.createElement('div');
      body.className = 'msg-body' + (isError ? ' msg-error' : '');
      if (isError) {
        body.textContent = text;
      } else {
        body.innerHTML = renderMarkdown(text);
      }
      row.appendChild(avatar);
      row.appendChild(body);
    }

    els.messages.appendChild(row);
    if (role === 'user') renderOutline();
    scrollToBottom();
    return row;
  }

  function createAssistantStream() {
    hideWelcome();
    const row = document.createElement('div');
    row.className = 'msg assistant';

    const avatar = document.createElement('div');
    avatar.className = 'msg-avatar';
    avatar.innerHTML = COMPASS_SVG;

    const body = document.createElement('div');
    body.className = 'msg-body';

    const typing = document.createElement('div');
    typing.className = 'typing';
    typing.innerHTML = '<span></span><span></span><span></span>';
    body.appendChild(typing);

    row.appendChild(avatar);
    row.appendChild(body);
    els.messages.appendChild(row);
    scrollToBottom();

    const tools = new Map();
    const RENDER_INTERVAL = 80;
    let processBox = null;
    let processBody = null;
    let processLabel = null;
    let answerBox = null;
    let activeThinkingBlock = null;
    let thinkingText = '';
    let thinkingTimer = null;
    let answerText = '';
    let answerTimer = null;
    let toolCount = 0;

    function stopTyping() {
      if (typing.parentNode) typing.remove();
    }

    function ensureProcess() {
      if (!processBox) {
        stopTyping();
        processBox = document.createElement('details');
        processBox.className = 'process running';
        processBox.innerHTML =
          '<summary>' +
          '<span class="spinner"></span>' +
          '<span class="process-label"></span>' +
          '<span class="process-chevron">▾</span>' +
          '</summary>' +
          '<div class="process-body"></div>';
        processBody = processBox.querySelector('.process-body');
        processLabel = processBox.querySelector('.process-label');
        body.insertBefore(processBox, answerBox || null);
      }
      return processBox;
    }

    function setStepLabel(text) {
      ensureProcess();
      processBox.classList.add('running');
      processLabel.textContent = text;
      scrollToBottom();
    }

    function finishProcessLabel() {
      if (!processBox) return;
      processBox.classList.remove('running');
      processLabel.textContent = toolCount
        ? `思考过程 · 调用工具 ${toolCount} 次`
        : '思考过程';
    }

    function ensureAnswer() {
      if (!answerBox) {
        answerBox = document.createElement('div');
        answerBox.className = 'msg-answer';
        body.appendChild(answerBox);
      }
      return answerBox;
    }

    function flushThinking() {
      thinkingTimer = null;
      if (activeThinkingBlock) {
        activeThinkingBlock.innerHTML = renderMarkdown(thinkingText);
        scrollToBottom();
      }
    }

    function flushAnswer() {
      answerTimer = null;
      if (answerBox) {
        answerBox.innerHTML = renderMarkdown(answerText);
        scrollToBottom();
      }
    }

    function finishThinking() {
      if (thinkingTimer) {
        clearTimeout(thinkingTimer);
        flushThinking();
      }
    }

    return {
      reasoningDelta(piece) {
        if (!piece) return;
        ensureProcess();
        setStepLabel('思考中');
        if (!activeThinkingBlock) {
          activeThinkingBlock = document.createElement('div');
          activeThinkingBlock.className = 'thinking-block';
          processBody.appendChild(activeThinkingBlock);
          thinkingText = '';
        }
        thinkingText += piece;
        if (!thinkingTimer) thinkingTimer = setTimeout(flushThinking, RENDER_INTERVAL);
        scrollToBottom();
      },

      answerDelta(piece) {
        if (!piece) return;
        stopTyping();
        if (processBox) {
          finishThinking();
          finishProcessLabel();
        }
        const box = ensureAnswer();
        answerText += piece;
        box.classList.add('streaming');
        if (!answerTimer) answerTimer = setTimeout(flushAnswer, RENDER_INTERVAL);
        scrollToBottom();
      },

      toolCall(id, name, args) {
        stopTyping();
        ensureProcess();
        finishThinking();
        activeThinkingBlock = null;
        thinkingText = '';
        toolCount += 1;
        setStepLabel(`调用 ${name} 中`);
        const card = document.createElement('div');
        card.className = 'tool-card';
        card.innerHTML =
          '<div class="tool-head">' +
          '<span class="tool-icon">⚙</span>' +
          '<span class="tool-name"></span>' +
          '<span class="tool-status running">运行中</span>' +
          '</div>' +
          '<div class="tool-body">' +
          '<div class="tool-section-label">参数</div>' +
          '<pre class="tool-args"></pre>' +
          '<div class="tool-result-wrap" hidden>' +
          '<div class="tool-section-label">返回</div>' +
          '<pre class="tool-result"></pre>' +
          '</div>' +
          '</div>';
        card.querySelector('.tool-name').textContent = name;
        card.querySelector('.tool-args').textContent = JSON.stringify(args || {}, null, 2);
        processBody.appendChild(card);
        tools.set(id, card);
        scrollToBottom();
      },

      toolResult(id, name, content) {
        const card = tools.get(id);
        if (!card) return;
        const status = card.querySelector('.tool-status');
        status.textContent = '';
        status.hidden = true;
        const wrap = card.querySelector('.tool-result-wrap');
        wrap.hidden = false;
        card.querySelector('.tool-result').textContent = content || '';
        setStepLabel('继续思考中');
        scrollToBottom();
      },

      answer(content, isError = false) {
        stopTyping();
        finishThinking();
        finishProcessLabel();
        if (answerTimer) {
          clearTimeout(answerTimer);
          answerTimer = null;
        }
        const box = ensureAnswer();
        box.classList.remove('streaming');
        if (isError) {
          box.textContent = content;
          box.classList.add('msg-error');
        } else {
          answerText = content;
          box.innerHTML = renderMarkdown(content);
        }
        scrollToBottom();
      },

      error(message) {
        this.answer(message, true);
      },
    };
  }

  // ---------- Conversations ----------

  function upsertConversationMeta(meta) {
    if (!meta || !meta.id) return;
    const index = state.conversations.findIndex((c) => c.id === meta.id);
    const item = {
      id: meta.id,
      title: meta.title || '新对话',
      created_at: meta.created_at || '',
      updated_at: meta.updated_at || '',
    };
    if (index >= 0) {
      state.conversations[index] = { ...state.conversations[index], ...item };
    } else {
      state.conversations.unshift(item);
    }
    state.conversations.sort((a, b) =>
      (b.updated_at || '').localeCompare(a.updated_at || '')
    );
  }

  function renderConversationList() {
    els.conversationList.innerHTML = '';
    if (!state.conversations.length) {
      const empty = document.createElement('div');
      empty.className = 'conversation-empty';
      empty.textContent = '暂无对话';
      els.conversationList.appendChild(empty);
      return;
    }
    state.conversations.forEach((conv) => {
      const item = document.createElement('div');
      item.className =
        'conversation' + (conv.id === state.currentConversationId ? ' active' : '');

      const title = document.createElement('span');
      title.className = 'conversation-title';
      title.textContent = conv.title || '新对话';

      const del = document.createElement('button');
      del.type = 'button';
      del.className = 'conversation-delete';
      del.title = '删除对话';
      del.setAttribute('aria-label', '删除对话');
      del.textContent = '×';
      del.addEventListener('click', (e) => {
        e.stopPropagation();
        deleteConversation(conv.id);
      });

      item.appendChild(title);
      item.appendChild(del);
      item.addEventListener('click', () => selectConversation(conv.id));
      els.conversationList.appendChild(item);
    });
  }

  function resetChatView() {
    els.messages.innerHTML = '';
    els.welcome.classList.remove('hidden');
    renderOutline();
  }

  async function selectConversation(id) {
    if (state.sending) {
      toast('正在回复中，请稍后再切换对话');
      return;
    }
    try {
      const res = await fetch(`/api/conversations/${encodeURIComponent(id)}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '加载对话失败');
      const conv = data.conversation;
      state.currentConversationId = conv.id;
      saveCurrentId(conv.id);
      renderConversationList();
      els.messages.innerHTML = '';
      renderOutline();
      const messages = conv.messages || [];
      if (messages.length) {
        hideWelcome();
        messages.forEach((m) => {
          if (m.role === 'user') {
            appendMessage('user', m.content || '', m.images || []);
          } else if (m.role === 'assistant') {
            appendMessage('assistant', m.content || '');
          }
        });
      } else {
        resetChatView();
      }
      scrollToBottom();
      updateOutlineActive();
    } catch (err) {
      toast(err.message);
    } finally {
      closeSidebar();
    }
  }

  async function loadConversations() {
    try {
      const res = await fetch('/api/conversations');
      const data = await res.json().catch(() => ({}));
      state.conversations = data.conversations || [];
    } catch (err) {
      state.conversations = [];
    }
    state.currentConversationId = loadCurrentId();
    renderConversationList();
    if (
      state.currentConversationId &&
      state.conversations.some((c) => c.id === state.currentConversationId)
    ) {
      await selectConversation(state.currentConversationId);
    } else if (state.conversations.length) {
      await selectConversation(state.conversations[0].id);
    } else {
      state.currentConversationId = null;
      saveCurrentId(null);
      resetChatView();
    }
  }

  async function createConversation() {
    const res = await fetch('/api/conversations', { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.conversation) {
      throw new Error(data.error || '新建对话失败');
    }
    const conv = data.conversation;
    state.currentConversationId = conv.id;
    saveCurrentId(conv.id);
    upsertConversationMeta(conv);
    renderConversationList();
    return conv;
  }

  async function deleteConversation(id) {
    if (state.sending) {
      toast('正在回复中，请稍后再删除对话');
      return;
    }
    const conv = state.conversations.find((c) => c.id === id);
    if (!confirm(`确定删除对话「${(conv && conv.title) || '新对话'}」吗？`)) return;
    try {
      const res = await fetch(`/api/conversations/${encodeURIComponent(id)}`, {
        method: 'DELETE',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '删除失败');
      state.conversations = state.conversations.filter((c) => c.id !== id);
      if (state.currentConversationId === id) {
        state.currentConversationId = null;
        saveCurrentId(null);
        resetChatView();
      }
      renderConversationList();
      toast('对话已删除');
    } catch (err) {
      toast(err.message);
    }
  }

  // ---------- Composer ----------

  function autoResize() {
    els.input.style.height = 'auto';
    els.input.style.height = `${Math.min(els.input.scrollHeight, 160)}px`;
  }

  function updateComposer() {
    const hasText = els.input.value.trim().length > 0;
    const hasImages = state.images.length > 0;
    els.sendBtn.disabled = state.sending || (!hasText && !hasImages);
  }

  function renderAttachments() {
    els.attachments.innerHTML = '';
    els.attachments.hidden = state.images.length === 0;
    state.images.forEach((item, index) => {
      const box = document.createElement('div');
      box.className = 'attachment';
      box.title = item.name;

      if (isPdfUrl(item.url) || /\.pdf$/i.test(item.name || '')) {
        const badge = document.createElement('span');
        badge.className = 'attachment-pdf-badge';
        badge.textContent = 'PDF';
        box.appendChild(badge);
      } else {
        const img = document.createElement('img');
        img.src = item.url;
        img.alt = item.name;
        box.appendChild(img);
      }

      const name = document.createElement('span');
      name.className = 'attachment-name';
      name.textContent = item.name;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = '×';
      btn.setAttribute('aria-label', '移除图片');
      btn.addEventListener('click', () => {
        state.images.splice(index, 1);
        renderAttachments();
        updateComposer();
      });

      box.appendChild(name);
      box.appendChild(btn);
      els.attachments.appendChild(box);
    });
  }

  async function uploadFiles(files) {
    const list = Array.from(files || []).filter(isSupportedFile);
    if (!list.length) return false;

    const room = MAX_IMAGES - state.images.length;
    if (room <= 0) {
      toast(`最多上传 ${MAX_IMAGES} 个文件`);
      return false;
    }
    const picked = list.slice(0, room);
    if (list.length > room) toast(`最多上传 ${MAX_IMAGES} 个文件`);

    try {
      let conversationId = state.currentConversationId;
      if (!conversationId) {
        const conv = await createConversation();
        conversationId = conv.id;
      }
      const form = new FormData();
      picked.forEach((file) => form.append('files', file));
      const res = await fetch(
        `/api/conversations/${encodeURIComponent(conversationId)}/uploads`,
        { method: 'POST', body: form }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || `上传失败 (${res.status})`);
      const uploaded = data.files || [];
      uploaded.forEach((file) => {
        state.images.push({ name: file.name, url: file.url });
      });
      renderAttachments();
      updateComposer();
      return uploaded.length > 0;
    } catch (err) {
      toast(`上传失败：${err.message}`);
      return false;
    }
  }

  async function sendMessage(textOverride) {
    if (state.sending) return;
    const text = (textOverride !== undefined ? textOverride : els.input.value).trim();
    const images = state.images.map((item) => item.url);
    if (!text && images.length === 0) return;

    state.sending = true;
    appendMessage('user', text, images);
    els.input.value = '';
    state.images = [];
    renderAttachments();
    autoResize();
    updateComposer();
    const stream = createAssistantStream();

    try {
      let conversationId = state.currentConversationId;
      if (!conversationId) {
        const conv = await createConversation();
        conversationId = conv.id;
      }
      const res = await fetch('/api/chat_stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, images, conversation_id: conversationId }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || `请求失败 (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let finished = false;

      while (!finished) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (!line.trim()) continue;
          const evt = JSON.parse(line);
          if (evt.type === 'reasoning_delta') {
            stream.reasoningDelta(evt.content || '');
          } else if (evt.type === 'answer_delta') {
            stream.answerDelta(evt.content || '');
          } else if (evt.type === 'tool_call') {
            stream.toolCall(evt.id, evt.name, evt.arguments);
          } else if (evt.type === 'tool_result') {
            stream.toolResult(evt.id, evt.name, evt.content);
          } else if (evt.type === 'conversation') {
            state.currentConversationId = evt.conversation_id;
            saveCurrentId(evt.conversation_id);
            upsertConversationMeta({
              id: evt.conversation_id,
              title: evt.title,
              created_at: evt.created_at,
              updated_at: evt.updated_at,
            });
            renderConversationList();
          } else if (evt.type === 'done') {
            stream.answer(evt.reply || '（空回复）');
            if (evt.conversation_id) {
              state.currentConversationId = evt.conversation_id;
              saveCurrentId(evt.conversation_id);
              upsertConversationMeta({
                id: evt.conversation_id,
                title: evt.title,
                updated_at: evt.updated_at,
              });
              renderConversationList();
            }
            finished = true;
          } else if (evt.type === 'error') {
            throw new Error(evt.error || '模型调用失败');
          }
        }
      }
      if (!finished) stream.answer('（连接已中断）', true);
    } catch (err) {
      stream.error(`请求出错：${err.message}`);
    } finally {
      state.sending = false;
      updateComposer();
      els.input.focus();
    }
  }

  // ---------- Sidebar ----------

  function closeSidebar() {
    els.app.classList.remove('sidebar-open');
  }

  function toggleSidebar() {
    if (window.matchMedia('(max-width: 860px)').matches) {
      els.app.classList.toggle('sidebar-open');
      return;
    }
    const collapsed = els.app.classList.toggle('sidebar-collapsed');
    localStorage.setItem('prosta-sidebar-collapsed', collapsed ? '1' : '0');
  }

  // ---------- Events ----------

  els.chatForm.addEventListener('submit', (e) => {
    e.preventDefault();
    sendMessage();
  });

  els.input.addEventListener('input', () => {
    autoResize();
    updateComposer();
  });

  els.input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (!els.sendBtn.disabled) sendMessage();
    }
  });

  els.input.addEventListener('paste', (e) => {
    const items = (e.clipboardData && e.clipboardData.items) || [];
    const files = [];
    for (const item of items) {
      if (item.type && item.type.startsWith('image/')) {
        const file = item.getAsFile();
        if (file) files.push(file);
      }
    }
    if (files.length) uploadFiles(files);
  });

  els.attachBtn.addEventListener('click', () => els.fileInput.click());
  els.fileInput.addEventListener('change', () => {
    uploadFiles(els.fileInput.files);
    els.fileInput.value = '';
  });

  let importProcessBox = null;
  let importProcessBody = null;
  let importProcessLabel = null;
  let importThinkingBlock = null;
  let importThinkingText = '';
  let importThinkingTimer = null;
  let importToolCount = 0;
  const importTools = new Map();

  function importScrollBottom() {
    els.importStream.scrollTop = els.importStream.scrollHeight;
  }

  function ensureImportProcess() {
    if (!importProcessBox) {
      importProcessBox = document.createElement('details');
      importProcessBox.className = 'process running';
      importProcessBox.innerHTML =
        '<summary>' +
        '<span class="spinner"></span>' +
        '<span class="process-label"></span>' +
        '<span class="process-chevron">▾</span>' +
        '</summary>' +
        '<div class="process-body"></div>';
      importProcessBody = importProcessBox.querySelector('.process-body');
      importProcessLabel = importProcessBox.querySelector('.process-label');
      els.importStream.appendChild(importProcessBox);
    }
    return importProcessBox;
  }

  function setImportStepLabel(text) {
    ensureImportProcess();
    importProcessBox.classList.add('running');
    importProcessLabel.textContent = text;
    importScrollBottom();
  }

  function finishImportProcessLabel() {
    if (!importProcessBox) return;
    importProcessBox.classList.remove('running');
    importProcessLabel.textContent = importToolCount
      ? `思考过程 · 调用工具 ${importToolCount} 次`
      : '思考过程';
  }

  function finishImportThinking() {
    if (importThinkingTimer) {
      clearTimeout(importThinkingTimer);
      importThinkingTimer = null;
    }
    if (importThinkingBlock) {
      importThinkingBlock.innerHTML = renderMarkdown(importThinkingText);
    }
    importThinkingBlock = null;
    importThinkingText = '';
  }

  function openImportModal(files) {
    els.importStream.innerHTML = '';
    els.importFooter.hidden = true;
    els.importFooter.innerHTML = '';
    els.importModal.hidden = false;
    els.importModal.classList.remove('done');
    els.importCloseBtn.disabled = true;
    els.importStatusText.textContent = '准备上传附件…';
    importProcessBox = null;
    importProcessBody = null;
    importProcessLabel = null;
    importThinkingBlock = null;
    importThinkingText = '';
    importThinkingTimer = null;
    importToolCount = 0;
    importTools.clear();
    const line = document.createElement('div');
    line.className = 'import-line';
    line.textContent = `待导入文件：${files.map((file) => file.name).join('、')}`;
    els.importStream.appendChild(line);
  }

  function importReasoningDelta(piece) {
    if (!piece) return;
    ensureImportProcess();
    setImportStepLabel('思考中');
    if (!importThinkingBlock) {
      importThinkingBlock = document.createElement('div');
      importThinkingBlock.className = 'thinking-block';
      importProcessBody.appendChild(importThinkingBlock);
      importThinkingText = '';
    }
    importThinkingText += piece;
    if (!importThinkingTimer) {
      importThinkingTimer = setTimeout(() => {
        importThinkingTimer = null;
        if (importThinkingBlock) {
          importThinkingBlock.innerHTML = renderMarkdown(importThinkingText);
        }
        importScrollBottom();
      }, 80);
    }
    importScrollBottom();
  }

  function importToolCall(id, name, args) {
    ensureImportProcess();
    finishImportThinking();
    importThinkingBlock = null;
    importThinkingText = '';
    importToolCount += 1;
    setImportStepLabel(`调用 ${name} 中`);
    const card = document.createElement('div');
    card.className = 'tool-card';
    card.innerHTML =
      '<div class="tool-head">' +
      '<span class="tool-icon">⚙</span>' +
      '<span class="tool-name"></span>' +
      '<span class="tool-status running">运行中</span>' +
      '</div>' +
      '<div class="tool-body">' +
      '<div class="tool-section-label">参数</div>' +
      '<pre class="tool-args"></pre>' +
      '<div class="tool-result-wrap" hidden>' +
      '<div class="tool-section-label">返回</div>' +
      '<pre class="tool-result"></pre>' +
      '</div>' +
      '</div>';
    card.querySelector('.tool-name').textContent = name;
    card.querySelector('.tool-args').textContent = JSON.stringify(args || {}, null, 2);
    importProcessBody.appendChild(card);
    importTools.set(id, card);
    importScrollBottom();
  }

  function importToolResult(id, name, content) {
    const card = importTools.get(id);
    if (!card) return;
    const status = card.querySelector('.tool-status');
    status.textContent = '';
    status.hidden = true;
    const wrap = card.querySelector('.tool-result-wrap');
    wrap.hidden = false;
    card.querySelector('.tool-result').textContent = content || '';
    setImportStepLabel('继续思考中');
    importScrollBottom();
  }

  function finishImportUI(evt) {
    finishImportThinking();
    finishImportProcessLabel();
    const imported = evt.imported || 0;
    const failed = evt.failed || 0;
    let summary;
    if (imported || failed) {
      summary = failed
        ? `导入完成：成功 ${imported} 条，失败 ${failed} 条`
        : `导入完成：成功 ${imported} 条`;
    } else {
      const reply = (evt.reply || '').replace(/\s+/g, ' ').trim().slice(0, 80);
      summary = reply ? `未导入题目：${reply}` : '未识别到可导入的题目';
    }
    els.importStatusText.textContent = '导入完成';
    els.importModal.classList.add('done');
    els.importFooter.hidden = false;
    els.importFooter.innerHTML = '';
    const summaryEl = document.createElement('div');
    summaryEl.className = 'import-summary';
    summaryEl.textContent = summary;
    els.importFooter.appendChild(summaryEl);
    if (evt.reply) {
      const replyEl = document.createElement('div');
      replyEl.className = 'import-reply';
      replyEl.textContent = evt.reply;
      els.importFooter.appendChild(replyEl);
    }
    importScrollBottom();
    toast(summary, 4000);
  }

  function failImportUI(message) {
    finishImportThinking();
    finishImportProcessLabel();
    els.importStatusText.textContent = '导入失败';
    els.importModal.classList.add('done');
    els.importFooter.hidden = false;
    els.importFooter.textContent = message;
    toast(`导入失败：${message}`, 4000);
  }

  function closeImportModal() {
    if (state.importing) return;
    els.importModal.hidden = true;
  }

  async function importProblems(files) {
    if (state.importing) return;
    const list = Array.from(files || []).filter(isSupportedFile);
    if (!list.length) {
      toast('请选择图片或 PDF 文件');
      return;
    }
    state.importing = true;
    els.importProblemBtn.disabled = true;
    const label = els.importProblemBtn.querySelector('span');
    const originalText = label.textContent;
    label.textContent = '导入中…';
    closeSidebar();
    openImportModal(list);
    let finished = false;
    try {
      const form = new FormData();
      list.forEach((file) => form.append('files', file));
      const res = await fetch('/api/import_problems', { method: 'POST', body: form });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || `导入失败 (${res.status})`);
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      while (!finished) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';
        for (const line of lines) {
          if (!line.trim()) continue;
          const evt = JSON.parse(line);
          if (evt.type === 'stage') {
            if (evt.message) {
              els.importStatusText.textContent = evt.message;
            }
          } else if (evt.type === 'reasoning_delta') {
            importReasoningDelta(evt.content || '');
          } else if (evt.type === 'tool_call') {
            importToolCall(evt.id, evt.name, evt.arguments);
          } else if (evt.type === 'tool_result') {
            importToolResult(evt.id, evt.name, evt.content);
          } else if (evt.type === 'done') {
            finishImportUI(evt);
            finished = true;
          } else if (evt.type === 'error') {
            throw new Error(evt.error || '导入失败');
          }
        }
      }
      if (!finished) throw new Error('连接已中断');
    } catch (err) {
      failImportUI(err.message);
    } finally {
      state.importing = false;
      els.importProblemBtn.disabled = false;
      els.importCloseBtn.disabled = false;
      label.textContent = originalText;
    }
  }

    // ---------- 题库预览 ----------

  const PROBLEM_TYPE_LABELS = {
    single_choice: '单选',
    multiple_choice: '多选',
    true_false: '判断',
    fill_blank: '填空',
    short_answer: '解答',
  };
  let problemIndex = null;
  let problemSeq = 0;
  let problemTimer = null;
  let problemItems = [];
  let problemSelectedKps = new Set();

  function formatProblemAnswer(answer) {
    if (typeof answer === 'string') return answer;
    if (typeof answer === 'number') return String(answer);
    if (typeof answer === 'boolean') return answer ? '正确' : '错误';
    if (Array.isArray(answer)) return answer.map((a) => String(a)).join('、');
    if (answer === null || answer === undefined) return '';
    return JSON.stringify(answer);
  }

  function closeProblemModal() {
    els.problemModal.hidden = true;
  }

  function closeProblemAddModal() {
    els.problemAddModal.hidden = true;
  }

  function currentProblemChapter() {
    if (!problemIndex) return null;
    const cid = els.problemChapterSelect.value;
    if (!cid || cid === 'all') return null;
    return (problemIndex.chapters || []).find((c) => c.chapter_id === cid) || null;
  }

  function kpsVisibleInFilter() {
    if (!problemIndex) return [];
    const chapter = currentProblemChapter();
    const chapters = chapter ? [chapter] : problemIndex.chapters || [];
    const out = [];
    chapters.forEach((ch) => {
      (ch.knowledge_points || []).forEach((kp) => out.push({ ...kp, chapter_id: ch.chapter_id }));
    });
    return out;
  }

  function updateKpSummary() {
    const n = problemSelectedKps.size;
    els.problemKpSummary.textContent = n ? `知识点：已选 ${n} 个` : '知识点：全部';
  }

  function populateProblemMeta(data) {
    problemIndex = {
      title: data.title || '题库',
      chapters: data.chapters || [],
      total: data.all_total || 0,
    };
    els.problemTitle.textContent = `${problemIndex.title}（共 ${problemIndex.total} 题）`;
    const prevChapter = els.problemChapterSelect.value || 'all';
    els.problemChapterSelect.innerHTML = '';
    const allOpt = document.createElement('option');
    allOpt.value = 'all';
    allOpt.textContent = `全部章节（${problemIndex.total}）`;
    els.problemChapterSelect.appendChild(allOpt);
    problemIndex.chapters.forEach((ch) => {
      const opt = document.createElement('option');
      opt.value = ch.chapter_id;
      opt.textContent = `第 ${ch.number} 章 ${ch.title}（${ch.question_count}）`;
      els.problemChapterSelect.appendChild(opt);
    });
    els.problemChapterSelect.value = Array.from(els.problemChapterSelect.options)
      .some((o) => o.value === prevChapter)
      ? prevChapter
      : 'all';
    const visible = kpsVisibleInFilter();
    const validIds = new Set(visible.map((kp) => kp.id));
    problemSelectedKps.forEach((kp) => {
      if (!validIds.has(kp)) problemSelectedKps.delete(kp);
    });
    els.problemKpOptions.innerHTML = '';
    visible.forEach((kp) => {
      const label = document.createElement('label');
      label.className = 'problem-kp-option';
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.value = kp.id;
      input.checked = problemSelectedKps.has(kp.id);
      input.addEventListener('change', () => {
        if (input.checked) problemSelectedKps.add(kp.id);
        else problemSelectedKps.delete(kp.id);
        updateKpSummary();
        loadProblems();
      });
      const text = document.createElement('span');
      text.textContent = `${kp.id} ${kp.title || ''}（${kp.count || 0}）`;
      label.appendChild(input);
      label.appendChild(text);
      els.problemKpOptions.appendChild(label);
    });
    updateKpSummary();
  }

  function renderProblemCard(q) {
    const card = document.createElement('div');
    card.className = 'problem-card';
    const head = document.createElement('div');
    head.className = 'problem-card-head';
    const idEl = document.createElement('span');
    idEl.className = 'problem-id';
    idEl.textContent = q.id || '';
    head.appendChild(idEl);
    const addTag = (text, cls) => {
      if (!text) return;
      const tag = document.createElement('span');
      tag.className = `problem-tag${cls ? ` ${cls}` : ''}`;
      if (text) tag.title = String(text);
      tag.textContent = text;
      head.appendChild(tag);
    };
    addTag(PROBLEM_TYPE_LABELS[q.type] || q.type || '');
    if (q.difficulty) addTag(`难度 ${q.difficulty}`);
    const kps = q.knowledge_points || [];
    const kpTitles = q.knowledge_point_titles || [];
    kps.forEach((kp, i) => {
      addTag(kpTitles[i] ? `${kp} ${kpTitles[i]}` : kp, 'problem-tag-kp');
    });
    if (q.topic) addTag(q.topic);
    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'problem-delete-btn';
    delBtn.textContent = '删除';
    delBtn.addEventListener('click', async () => {
      if (!window.confirm(`确定删除题目 ${q.id} 吗？（软删除，可在数据中恢复）`)) return;
      try {
        const res = await fetch(`/api/problems/${encodeURIComponent(q.id)}`, { method: 'DELETE' });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || '删除失败');
        showToast(`已删除 ${q.id}`);
        await loadProblems();
      } catch (err) {
        showToast(err.message || '删除失败');
      }
    });
    head.appendChild(delBtn);
    card.appendChild(head);

    const prompt = document.createElement('div');
    prompt.className = 'problem-prompt';
    prompt.innerHTML = renderMarkdown(q.prompt || '');
    card.appendChild(prompt);

    if (q.options && typeof q.options === 'object') {
      const opts = document.createElement('div');
      opts.className = 'problem-options';
      Object.keys(q.options).forEach((key) => {
        const row = document.createElement('div');
        row.className = 'problem-option';
        row.innerHTML =
          `<span class="problem-option-key">${escapeHtml(key)}.</span>` +
          `<span class="problem-option-body">${renderMarkdown(String(q.options[key] || ''))}</span>`;
        opts.appendChild(row);
      });
      card.appendChild(opts);
    }

    const details = document.createElement('details');
    details.className = 'problem-answer';
    const summary = document.createElement('summary');
    summary.textContent = '显示答案与解析';
    details.appendChild(summary);
    const answer = document.createElement('div');
    answer.className = 'problem-answer-body';
    const answerLabel = document.createElement('div');
    answerLabel.className = 'problem-field-label';
    answerLabel.textContent = '答案';
    const answerText = document.createElement('div');
    answerText.innerHTML = renderMarkdown(formatProblemAnswer(q.answer));
    answer.appendChild(answerLabel);
    answer.appendChild(answerText);
    if (q.analysis) {
      const analysisLabel = document.createElement('div');
      analysisLabel.className = 'problem-field-label';
      analysisLabel.textContent = '解析';
      const analysisText = document.createElement('div');
      analysisText.innerHTML = renderMarkdown(q.analysis);
      answer.appendChild(analysisLabel);
      answer.appendChild(analysisText);
    }
    details.appendChild(answer);
    card.appendChild(details);
    return card;
  }

  async function loadProblems(append = false) {
    const seq = ++problemSeq;
    const offset = append ? problemItems.length : 0;
    const params = new URLSearchParams({ limit: '50', offset: String(offset) });
    const chapterId = els.problemChapterSelect.value;
    if (chapterId && chapterId !== 'all') params.set('chapter_id', chapterId);
    problemSelectedKps.forEach((kp) => params.append('knowledge_point', kp));
    const problemType = els.problemTypeSelect.value;
    if (problemType) params.set('type', problemType);
    const difficulty = els.problemDifficultySelect.value;
    if (difficulty) params.set('difficulty', difficulty);
    const query = els.problemSearchInput.value.trim();
    if (query) params.set('q', query);
    if (!append) {
      els.problemMeta.textContent = '加载中…';
      els.problemList.innerHTML = '';
      problemItems = [];
    }
    try {
      const res = await fetch(`/api/problems?${params.toString()}`);
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '题目读取失败');
      if (seq !== problemSeq) return;
      populateProblemMeta(data);
      if (append) {
        els.problemList
          .querySelectorAll('.problem-more, .problem-empty')
          .forEach((node) => node.remove());
      } else {
        els.problemList.innerHTML = '';
      }
      problemItems = problemItems.concat(data.questions || []);
      const chapter = currentProblemChapter();
      const scope = chapter ? `第 ${chapter.number} 章 ${chapter.title}` : '全部章节';
      els.problemMeta.textContent =
        `${scope} · 共 ${data.total} 题 · 题库共 ${data.all_total} 题` +
        (problemSelectedKps.size ? ` · 已选知识点 ${problemSelectedKps.size} 个` : '') +
        (problemType ? ` · ${PROBLEM_TYPE_LABELS[problemType] || problemType}` : '') +
        (difficulty ? ` · 难度 ${difficulty}` : '') +
        (query ? ` · 搜索：${query}` : '');
      (data.questions || []).forEach((q) => {
        els.problemList.appendChild(renderProblemCard(q));
      });
      if (!data.total) {
        const empty = document.createElement('div');
        empty.className = 'problem-empty';
        empty.textContent = '没有匹配的题目';
        els.problemList.appendChild(empty);
      } else if (problemItems.length < data.total) {
        const more = document.createElement('button');
        more.type = 'button';
        more.className = 'ghost-btn problem-more';
        more.textContent = `加载更多（已显示 ${problemItems.length} / ${data.total}）`;
        more.addEventListener('click', () => loadProblems(true));
        els.problemList.appendChild(more);
      } else if (append) {
        const end = document.createElement('div');
        end.className = 'problem-empty';
        end.textContent = `已显示全部 ${data.total} 题`;
        els.problemList.appendChild(end);
      }
      els.problemList.scrollTop = append ? els.problemList.scrollTop : 0;
    } catch (err) {
      if (seq !== problemSeq) return;
      els.problemMeta.textContent = '';
      els.problemList.innerHTML = '';
      const box = document.createElement('div');
      box.className = 'problem-empty';
      box.textContent = err.message;
      els.problemList.appendChild(box);
    }
  }

  async function openProblemPreview() {
    closeSidebar();
    els.problemModal.hidden = false;
    els.problemSearchInput.value = '';
    els.problemMeta.textContent = '加载中…';
    els.problemList.innerHTML = '';
    try {
      const res = await fetch('/api/problems?limit=1');
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '题库读取失败');
      populateProblemMeta(data);
      await loadProblems();
    } catch (err) {
      els.problemMeta.textContent = '';
      els.problemList.innerHTML = '';
      const box = document.createElement('div');
      box.className = 'problem-empty';
      box.textContent = err.message;
      els.problemList.appendChild(box);
    }
  }

  function renderAddKpOptions() {
    els.problemAddKps.innerHTML = '';
    (problemIndex && problemIndex.chapters ? problemIndex.chapters : []).forEach((ch) => {
      const group = document.createElement('div');
      group.className = 'problem-kp-group';
      const title = document.createElement('div');
      title.className = 'problem-kp-group-title';
      title.textContent = `第 ${ch.number} 章 ${ch.title}`;
      group.appendChild(title);
      const box = document.createElement('div');
      box.className = 'problem-kp-group-options';
      (ch.knowledge_points || []).forEach((kp) => {
        const label = document.createElement('label');
        label.className = 'problem-kp-option';
        const input = document.createElement('input');
        input.type = 'checkbox';
        input.value = kp.id;
        const span = document.createElement('span');
        span.textContent = `${kp.id} ${kp.title || ''}`;
        label.appendChild(input);
        label.appendChild(span);
        box.appendChild(label);
      });
      group.appendChild(box);
      els.problemAddKps.appendChild(group);
    });
  }

  async function openProblemAddModal() {
    try {
      if (!problemIndex) {
        const res = await fetch('/api/problems?limit=1');
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || '题库读取失败');
        problemIndex = { chapters: data.chapters || [] };
      }
      renderAddKpOptions();
      els.problemAddForm.reset();
      els.problemAddDifficulty.value = '3';
      els.problemAddError.textContent = '';
      els.problemAddModal.hidden = false;
    } catch (err) {
      showToast(err.message || '题库读取失败');
    }
  }

  function parseOptionsText(text) {
    const options = {};
    String(text || '').split(/\r?\n/).forEach((line) => {
      const trimmed = line.trim();
      if (!trimmed) return;
      const m = trimmed.match(/^([A-Za-z])[.、:：)．\s]+(.*)$/);
      if (m) options[m[1].toUpperCase()] = m[2].trim();
      else options[`_raw_${Object.keys(options).length}`] = trimmed;
    });
    if (Object.keys(options).some((k) => k.startsWith('_raw_'))) {
      throw new Error('选项格式应为每行一个：A. 内容');
    }
    return options;
  }

  function parseAddAnswer(type, raw) {
    const text = String(raw || '').trim();
    if (type === 'single_choice') return text.toUpperCase();
    if (type === 'multiple_choice') {
      return text
        .split(/[\s,，、]+/)
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean);
    }
    if (type === 'true_false') {
      const lower = text.toLowerCase();
      if (['true', '正确', 't', '对', '1'].includes(lower)) return true;
      if (['false', '错误', 'f', '错', '0'].includes(lower)) return false;
      throw new Error('判断题答案请填 true / false（或 正确 / 错误）');
    }
    return text;
  }

  async function submitProblemAdd(e) {
    e.preventDefault();
    els.problemAddError.textContent = '';
    const kps = Array.from(
      els.problemAddKps.querySelectorAll('input[type="checkbox"]:checked')
    ).map((el) => el.value);
    if (!kps.length) {
      els.problemAddError.textContent = '请至少选择一个知识点';
      return;
    }
    const type = els.problemAddType.value;
    const payload = {
      knowledge_points: kps,
      type,
      difficulty: Number(els.problemAddDifficulty.value),
      prompt: els.problemAddPrompt.value.trim(),
      answer: parseAddAnswer(type, els.problemAddAnswer.value),
      analysis: els.problemAddAnalysis.value.trim(),
    };
    try {
      if (!payload.prompt) throw new Error('请填写题干');
      if (type === 'single_choice' || type === 'multiple_choice') {
        payload.options = parseOptionsText(els.problemAddOptions.value);
        if (Object.keys(payload.options).length < 2) {
          throw new Error('选择题至少需要两个选项');
        }
      }
      els.problemAddSubmit.disabled = true;
      const res = await fetch('/api/problems', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '添加失败');
      closeProblemAddModal();
      showToast(`已添加题目 ${data.question ? data.question.id : ''}`);
      await loadProblems();
    } catch (err) {
      els.problemAddError.textContent = err.message || '添加失败';
    } finally {
      els.problemAddSubmit.disabled = false;
    }
  }

  els.previewProblemsBtn.addEventListener('click', openProblemPreview);
  els.problemCloseBtn.addEventListener('click', closeProblemModal);
  els.problemModal.addEventListener('click', (e) => {
    if (e.target === els.problemModal) closeProblemModal();
  });
  els.problemChapterSelect.addEventListener('change', () => {
    if (problemIndex) populateProblemMeta({
      title: problemIndex.title,
      chapters: problemIndex.chapters,
      all_total: problemIndex.total,
    });
    loadProblems();
  });
  els.problemTypeSelect.addEventListener('change', () => loadProblems());
  els.problemDifficultySelect.addEventListener('change', () => loadProblems());
  els.problemSearchInput.addEventListener('input', () => {
    if (problemTimer) clearTimeout(problemTimer);
    problemTimer = setTimeout(() => {
      problemTimer = null;
      loadProblems();
    }, 250);
  });
  els.problemAddBtn.addEventListener('click', openProblemAddModal);
  els.problemAddCloseBtn.addEventListener('click', closeProblemAddModal);
  els.problemAddModal.addEventListener('click', (e) => {
    if (e.target === els.problemAddModal) closeProblemAddModal();
  });
  els.problemAddForm.addEventListener('submit', submitProblemAdd);

  els.importProblemBtn.addEventListener('click', () => {
    if (state.importing) return;
    els.problemFileInput.click();
  });
  els.problemFileInput.addEventListener('change', () => {
    const files = Array.from(els.problemFileInput.files || []);
    els.problemFileInput.value = '';
    importProblems(files);
  });

  function hasDraggedFiles(e) {
    return e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files');
  }

  let dragDepth = 0;
  document.addEventListener('dragenter', (e) => {
    if (!hasDraggedFiles(e)) return;
    e.preventDefault();
    dragDepth += 1;
    els.app.classList.add('dragging');
  });
  document.addEventListener('dragover', (e) => {
    if (hasDraggedFiles(e)) e.preventDefault();
  });
  document.addEventListener('dragleave', () => {
    if (!dragDepth) return;
    dragDepth -= 1;
    if (dragDepth <= 0) {
      dragDepth = 0;
      els.app.classList.remove('dragging');
    }
  });
  document.addEventListener('drop', (e) => {
    if (!hasDraggedFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    els.app.classList.remove('dragging');
    uploadFiles(e.dataTransfer.files);
  });

  document.querySelectorAll('.suggestion').forEach((btn) => {
    btn.addEventListener('click', () => sendMessage(btn.dataset.prompt || ''));
  });

  els.newChatBtn.addEventListener('click', () => {
    if (state.sending) return;
    state.currentConversationId = null;
    saveCurrentId(null);
    renderConversationList();
    resetChatView();
    els.input.value = '';
    state.images = [];
    renderAttachments();
    autoResize();
    updateComposer();
    closeSidebar();
    els.input.focus();
  });

  els.resetStateBtn.addEventListener('click', async () => {
    if (!confirm('确定要重置所有学习进度吗？章节熟悉度和答题记录都会清空。')) return;
    closeSidebar();
    try {
      const res = await fetch('/api/reset_state', { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || '重置失败');
      toast(`已重置：${data.chapters} 章 · ${data.problems} 题`);
    } catch (err) {
      toast(err.message);
    }
  });

  els.chatScroll.addEventListener('scroll', () => {
    if (outlineRaf) return;
    outlineRaf = requestAnimationFrame(() => {
      outlineRaf = null;
      updateOutlineActive();
    });
  });

  els.importCloseBtn.addEventListener('click', closeImportModal);
  els.importModal.addEventListener('click', (e) => {
    if (e.target === els.importModal) closeImportModal();
  });

  els.menuBtn.addEventListener('click', toggleSidebar);
  els.overlay.addEventListener('click', closeSidebar);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!els.importModal.hidden) closeImportModal();
      if (!els.problemModal.hidden) closeProblemModal();
      if (!els.problemAddModal.hidden) closeProblemAddModal();
      closeSidebar();
    }
  });

  if (localStorage.getItem('prosta-sidebar-collapsed') === '1') {
    els.app.classList.add('sidebar-collapsed');
  }
  applyCompassIcons();
  state.currentConversationId = loadCurrentId();
  renderConversationList();
  updateComposer();
  els.input.focus();
  loadConversations();
})();
