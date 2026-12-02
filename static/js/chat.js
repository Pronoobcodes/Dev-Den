window.chatPage = function () {
  return {
    root: null,
    config: null,
    socket: null,
    reconnectTimer: null,
    reconnectDelay: 1000,
    pending: new Map(),
    clientCounter: 0,
    peopleSearchOpen: false,

    init() {
      this.root = this.$el;
      this.onSubmit = (event) => this.handleSubmit(event);
      this.onKeydown = (event) => this.handleKeydown(event);
      this.onAfterSwap = (event) => {
        if (event.detail && event.detail.target?.id === 'chat-pane') {
          this.syncThread();
        }
        if (event.detail && event.detail.target?.id === 'message-list') {
          this.scrollBottom();
        }
      };
      this.onNotification = (event) => {
        const data = event.detail || {};
        if (
          this.config?.other_user_id &&
          Number(data.sender_id) === Number(this.config.other_user_id)
        ) {
          event.preventDefault();
          this.handleMessage(data);
          this.sendRead();
        }
      };

      this.root.addEventListener('submit', this.onSubmit, true);
      this.root.addEventListener('keydown', this.onKeydown);
      this.root.addEventListener('htmx:afterSwap', this.onAfterSwap);
      window.addEventListener('chat:notification', this.onNotification);
      this.syncThread();
    },

    destroy() {
      this.root?.removeEventListener('submit', this.onSubmit, true);
      this.root?.removeEventListener('keydown', this.onKeydown);
      this.root?.removeEventListener('htmx:afterSwap', this.onAfterSwap);
      window.removeEventListener('chat:notification', this.onNotification);
      this.closeSocket();
      this.pending.forEach((item) => clearTimeout(item.timer));
      this.pending.clear();
    },

    readConfig() {
      const element = this.root.querySelector('#chat-config');
      if (!element) return null;
      try {
        return JSON.parse(element.textContent);
      } catch (error) {
        console.error('Unable to read chat configuration.', error);
        return null;
      }
    },

    syncThread() {
      const nextConfig = this.readConfig();
      if (!nextConfig) return;
      const changed = (
        this.config?.other_user_id !== nextConfig.other_user_id ||
        this.config?.socket_path !== nextConfig.socket_path
      );
      this.config = nextConfig;

      const shell = this.root.querySelector('#messages-shell');
      const hasThread = Boolean(this.config.other_user_id && this.config.socket_path);
      shell?.classList.toggle('show-list', !hasThread);
      shell?.classList.toggle('show-thread', hasThread);

      if (changed) {
        this.closeSocket();
        if (hasThread) this.connect();
      }
      if (hasThread) this.scrollBottom();
    },

    connect() {
      if (!this.config?.socket_path || this.socket) return;
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const socket = new WebSocket(
        `${protocol}//${window.location.host}${this.config.socket_path}`
      );
      this.socket = socket;

      socket.addEventListener('open', () => {
        if (this.socket !== socket) return;
        this.reconnectDelay = 1000;
        this.sendRead();
      });
      socket.addEventListener('message', (event) => {
        if (this.socket !== socket) return;
        this.handleSocketMessage(event.data);
      });
      socket.addEventListener('close', (event) => {
        if (this.socket !== socket) return;
        this.socket = null;
        if ([4400, 4401, 4403, 4404].includes(event.code)) {
          window.toast.error('This conversation is unavailable.');
          return;
        }
        this.scheduleReconnect();
      });
      socket.addEventListener('error', () => {
        if (this.socket === socket) {
          console.error('Private message WebSocket error.');
        }
      });
    },

    closeSocket() {
      if (this.reconnectTimer) {
        clearTimeout(this.reconnectTimer);
        this.reconnectTimer = null;
      }
      const socket = this.socket;
      this.socket = null;
      if (socket) socket.close();
    },

    scheduleReconnect() {
      if (!this.config?.socket_path || this.reconnectTimer) return;
      const delay = this.reconnectDelay;
      this.reconnectDelay = Math.min(this.reconnectDelay * 2, 30000);
      this.reconnectTimer = window.setTimeout(() => {
        this.reconnectTimer = null;
        this.connect();
      }, delay);
    },

    handleSocketMessage(raw) {
      let data;
      try {
        data = JSON.parse(raw);
      } catch (error) {
        console.error('Received invalid private message data.', error);
        return;
      }
      if (data.type === 'message') {
        this.handleMessage(data);
        if (Number(data.sender_id) !== Number(this.config.current_user_id)) {
          this.sendRead();
        }
      } else if (data.type === 'read') {
        this.markMessagesRead(data);
      } else if (data.type === 'error') {
        this.markSendFailed(data);
        window.toast.error(data.message || 'Unable to send this message.');
      }
    },

    handleMessage(data) {
      const messageId = Number(data.id);
      if (!Number.isSafeInteger(messageId) || messageId <= 0) return;
      if (document.getElementById(`message-${messageId}`)) return;

      let existing = null;
      if (data.client_id) {
        existing = [...this.root.querySelectorAll('[data-client-id]')]
          .find((element) => element.dataset.clientId === data.client_id);
      }
      const element = this.createMessageElement(data, messageId);
      if (existing) {
        const pending = this.pending.get(data.client_id);
        if (pending) clearTimeout(pending.timer);
        this.pending.delete(data.client_id);
        existing.replaceWith(element);
      } else {
        this.root.querySelector('#message-list')?.append(element);
      }
      this.scrollBottom();
      window.lucide?.createIcons();
    },

    createMessageElement(data, messageId) {
      const ownMessage = Number(data.sender_id) === Number(this.config.current_user_id);
      const wrapper = document.createElement('div');
      if (messageId > 0) {
        wrapper.id = `message-${messageId}`;
        wrapper.dataset.messageId = String(messageId);
      }
      wrapper.dataset.messageSender = String(data.sender_id);
      wrapper.dataset.messageRead = 'false';
      wrapper.className = `bubble-in flex items-end gap-2${ownMessage ? ' justify-end' : ''}`;

      if (!ownMessage) {
        const avatar = document.createElement('img');
        avatar.src = data.sender_avatar || this.config.other_avatar;
        avatar.alt = data.sender_name || this.config.other_name || '';
        avatar.className = 'mb-0.5 h-6 w-6 rounded-full object-cover';
        wrapper.append(avatar);
      }

      const group = document.createElement('div');
      group.className = 'group relative max-w-[82%]';
      const bubble = document.createElement('div');
      bubble.className = ownMessage
        ? 'chat-message-body rounded-2xl rounded-br-md bg-gradient-to-br from-indigo-500 to-blue-600 px-3.5 py-2.5 text-xs leading-5 text-white shadow-lg shadow-indigo-900/20'
        : 'chat-message-body rounded-2xl rounded-bl-md border border-white/[.07] bg-white/[.045] px-3.5 py-2.5 text-xs leading-5 text-slate-200';
      bubble.textContent = data.body || data.message || '';

      const time = document.createElement('span');
      time.className = `pointer-events-none absolute -bottom-5 ${ownMessage ? 'right-8' : 'left-1'} hidden whitespace-nowrap text-[9px] text-slate-600 group-hover:block`;
      const created = new Date(data.created || Date.now());
      time.textContent = Number.isNaN(created.getTime())
        ? ''
        : new Intl.DateTimeFormat(undefined, {
          hour: '2-digit',
          minute: '2-digit',
          hour12: false
        }).format(created);
      group.append(bubble, time);
      wrapper.append(group);

      if (ownMessage) {
        const status = document.createElement('span');
        status.className = 'mb-0.5 shrink-0 text-[9px] text-slate-600';
        status.dataset.messageStatus = '';
        const icon = document.createElement('i');
        icon.dataset.lucide = 'check';
        icon.className = 'h-3 w-3';
        status.append(icon);
        wrapper.append(status);
      }
      return wrapper;
    },

    markMessagesRead(data) {
      if (Number(data.reader_id) !== Number(this.config.other_user_id)) return;
      const upTo = Number(data.up_to);
      this.root.querySelectorAll('[data-message-sender][data-message-id]').forEach((message) => {
        if (
          Number(message.dataset.messageSender) !== Number(this.config.current_user_id) ||
          Number(message.dataset.messageId) > upTo
        ) return;
        message.dataset.messageRead = 'true';
        const status = message.querySelector('[data-message-status]');
        if (!status) return;
        status.replaceChildren();
        const icon = document.createElement('i');
        icon.dataset.lucide = 'check-check';
        icon.className = 'h-3 w-3 text-indigo-300';
        status.append(icon);
      });
      window.lucide?.createIcons();
    },

    markSendFailed(data) {
      const pending = this.pending.get(data.client_id);
      if (!pending) return;
      clearTimeout(pending.timer);
      this.pending.delete(data.client_id);
      pending.element.dataset.messageFailed = 'true';
      const status = pending.element.querySelector('[data-message-status]');
      if (status) status.textContent = 'Not sent';
    },

    handleSubmit(event) {
      if (event.target.id !== 'chat-form' || this.socket?.readyState !== WebSocket.OPEN) return;
      const form = event.target;
      const input = form.elements.body;
      const body = input.value.trim();
      if (!body || body.length > 2000) return;
      event.preventDefault();
      event.stopPropagation();

      const clientId = window.crypto?.randomUUID
        ? window.crypto.randomUUID()
        : `${Date.now()}-${++this.clientCounter}`;
      const message = {
        body,
        message: body,
        sender_id: this.config.current_user_id,
        created: new Date().toISOString()
      };
      const optimistic = this.createMessageElement(message, 0);
      optimistic.removeAttribute('id');
      optimistic.dataset.clientId = clientId;
      optimistic.dataset.messagePending = 'true';
      this.root.querySelector('#message-list')?.append(optimistic);
      this.scrollBottom();

      try {
        this.socket.send(JSON.stringify({ type: 'message', message: body, client_id: clientId }));
      } catch (error) {
        optimistic.remove();
        window.toast.error('Connection lost. Submit again to send by HTTP.');
        return;
      }

      const timer = window.setTimeout(() => {
        const pending = this.pending.get(clientId);
        if (!pending) return;
        this.pending.delete(clientId);
        pending.element.dataset.messageFailed = 'true';
        const status = pending.element.querySelector('[data-message-status]');
        if (status) status.textContent = 'Not sent';
        if (!input.value) input.value = body;
        window.toast.error('Message delivery could not be confirmed.');
      }, 15000);
      this.pending.set(clientId, { element: optimistic, timer });
      input.value = '';
      input.style.height = '';
    },

    handleKeydown(event) {
      if (event.target.id === 'chat-composer' && event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        event.target.form.requestSubmit();
      }
    },

    sendRead() {
      if (this.socket?.readyState === WebSocket.OPEN) {
        this.socket.send(JSON.stringify({ type: 'read' }));
      }
    },

    scrollBottom() {
      window.requestAnimationFrame(() => {
        const scroll = this.root.querySelector('#message-scroll');
        if (scroll) scroll.scrollTop = scroll.scrollHeight;
      });
    },

    openPeopleSearch() {
      this.peopleSearchOpen = true;
      this.$nextTick(() => this.root.querySelector('#people-search-query')?.focus());
    },

    closePeopleSearch() {
      this.peopleSearchOpen = false;
    },

    showConversationList() {
      const shell = this.root.querySelector('#messages-shell');
      shell?.classList.add('show-list');
      shell?.classList.remove('show-thread');
    }
  };
};
