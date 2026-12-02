// Global DevBlog behavior. Loaded once before Alpine initializes.

document.addEventListener('alpine:init', () => {
  Alpine.store('toasts', {
    items: [],
    counter: 0,
    add(type, message) {
      const item = {
        id: ++this.counter,
        type: type || 'info',
        message,
        remaining: 4000,
        paused: false,
        timer: null,
        expiresAt: null
      };
      this.items.push(item);
      this.start(item);
      return item.id;
    },
    start(item) {
      item.expiresAt = Date.now() + item.remaining;
      item.timer = setTimeout(() => {
        item.remaining = 0;
        this.remove(item.id);
      }, item.remaining);
    },
    pause(id) {
      const item = this.items.find((toast) => toast.id === id);
      if (!item || item.paused) return;
      item.paused = true;
      item.remaining = Math.max(0, item.expiresAt - Date.now());
      clearTimeout(item.timer);
    },
    resume(id) {
      const item = this.items.find((toast) => toast.id === id);
      if (!item || !item.paused) return;
      item.paused = false;
      item.remaining = Math.max(500, item.remaining);
      this.start(item);
    },
    remove(id) {
      const item = this.items.find((toast) => toast.id === id);
      if (item && item.timer) clearTimeout(item.timer);
      this.items = this.items.filter((toast) => toast.id !== id);
    }
  });

  Alpine.store('confirm', {
    opened: false,
    typed: '',
    options: {},
    open(options = {}) {
      this.options = {
        title: 'Are you sure?',
        message: 'This action cannot be undone.',
        confirmText: 'Confirm',
        danger: false,
        phrase: '',
        formAction: '',
        onConfirm: null,
        ...options
      };
      this.typed = '';
      this.opened = true;
    },
    close() {
      this.opened = false;
      this.typed = '';
    }
  });

  Alpine.store('unread', {
    count: 0,
    increment() {
      this.count += 1;
    }
  });
});

function shell() {
  const data = document.body.dataset;
  const urls = {
    home: data.homeUrl,
    categories: data.categoriesUrl,
    activity: data.activityUrl,
    inbox: data.inboxUrl
  };

  return {
    loggedIn: data.authenticated === 'true',
    active: '',
    scrolled: false,
    progress: 0,
    scrollY: 0,
    mobileOpen: false,
    avatarOpen: false,
    searchOpen: false,
    searchQuery: '',
    pillLeft: 0,
    pillWidth: 0,
    pillVisible: false,
    recentSearches: Alpine.$persist(['design systems', 'thoughtful engineering']).as('devblog-searches'),
    get unread() {
      return Alpine.store('unread').count;
    },
    links: [
      { name: 'Home', label: 'Home', href: urls.home },
      { name: 'Categories', label: 'Categories', href: urls.categories },
      { name: 'Activity', label: 'Activity', href: urls.activity },
      { name: 'Messages', label: 'Messages', href: urls.inbox }
    ],
    init() {
      this.active = this.$el.querySelector('[data-nav-list="desktop"] [aria-current="page"]')?.dataset.navName || '';
      Alpine.store('unread').count = Number(data.unreadCount) || 0;
      this.$watch('active', () => this.$nextTick(() => this.measureActive()));

      const updateScroll = () => {
        this.scrolled = window.scrollY > 16;
        this.scrollY = window.scrollY;
        const scrollable = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        this.progress = Math.min(100, (window.scrollY / scrollable) * 100);
      };
      window.addEventListener('scroll', updateScroll, { passive: true });
      window.addEventListener('resize', () => this.measureActive());
      updateScroll();
      this.$nextTick(() => {
        this.measureActive();
        if (window.lucide) window.lucide.createIcons();
      });
    },
    syncActive() {
      const routes = {
        '/': 'Home',
        '/categories/': 'Categories',
        '/activity-page/': 'Activity',
        '/messages/': 'Messages'
      };
      const path = window.location.pathname;
      const pathSegments = path.split('/').filter(Boolean);
      const isPrivateMessages = pathSegments.length === 2 && pathSegments[0] === 'messages';
      this.active = routes[path] || (isPrivateMessages ? 'Messages' : '');
      this.$nextTick(() => this.measureActive());
    },
    measureActive() {
      const link = this.$el.querySelector('[data-nav-list="desktop"] a[data-nav-name][aria-current="page"]');
      if (!link) {
        this.pillVisible = false;
        return;
      }
      const nav = link.parentElement.getBoundingClientRect();
      const rect = link.getBoundingClientRect();
      this.pillLeft = rect.left - nav.left;
      this.pillWidth = rect.width;
      this.pillVisible = true;
    },
    movePill(event) {
      const nav = event.currentTarget.parentElement.getBoundingClientRect();
      const rect = event.currentTarget.getBoundingClientRect();
      this.pillLeft = rect.left - nav.left;
      this.pillWidth = rect.width;
      this.pillVisible = true;
    },
    openSearch() {
      this.searchOpen = true;
      this.mobileOpen = false;
      document.body.style.overflow = 'hidden';
      this.$nextTick(() => this.$refs.searchInput?.focus());
    },
    closeSearch() {
      this.searchOpen = false;
      document.body.style.overflow = '';
    },
    handleKeys(event) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        this.openSearch();
      }
      if (event.key === 'Escape') {
        this.closeSearch();
        this.avatarOpen = false;
        this.mobileOpen = false;
        document.body.style.overflow = '';
      }
    },
    searchKeys(event) {
      const links = [...document.querySelectorAll('#search-results [data-search-item]')];
      if (!links.length) return;
      if (event.key === 'Enter') {
        if (document.activeElement.matches('[data-search-item]')) {
          event.preventDefault();
          document.activeElement.click();
        }
        return;
      }
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      event.preventDefault();
      const currentIndex = links.indexOf(document.activeElement);
      const step = event.key === 'ArrowDown' ? 1 : -1;
      const nextIndex = Math.max(0, Math.min(links.length - 1, currentIndex + step));
      links[nextIndex].focus();
    },
    rememberSearch(value = this.searchQuery) {
      const query = value.trim();
      if (query) {
        this.recentSearches.unshift(query);
        this.recentSearches = [...new Set(this.recentSearches)].slice(0, 5);
      }
      this.closeSearch();
    },
    pauseToast(id) {
      this.$store.toasts.pause(id);
    },
    resumeToast(id) {
      this.$store.toasts.resume(id);
    }
  };
}

window.shell = shell;

window.toast = {
  success: (message) => Alpine.store('toasts').add('success', message),
  error: (message) => Alpine.store('toasts').add('error', message),
  warning: (message) => Alpine.store('toasts').add('warning', message),
  info: (message) => Alpine.store('toasts').add('info', message)
};

function showToast(event) {
  const detail = event.detail || {};
  const type = ['success', 'error', 'warning', 'info'].includes(detail.type) ? detail.type : 'info';
  const message = detail.message || detail.text || 'Done';
  Alpine.store('toasts').add(type, message);
}

document.addEventListener('DOMContentLoaded', () => {
  if (window.htmx) {
    window.htmx.config.globalViewTransitions = true;
    window.htmx.config.defaultSwapStyle = 'innerHTML';

    document.body.addEventListener('htmx:beforeRequest', () => {
      document.querySelector('#global-loading')?.classList.replace('scale-x-0', 'scale-x-100');
    });

    document.body.addEventListener('htmx:afterRequest', () => {
      document.querySelector('#global-loading')?.classList.replace('scale-x-100', 'scale-x-0');
    });

    document.body.addEventListener('htmx:responseError', (event) => {
      window.toast.error('Something went wrong. Please try again.');
      if ([401, 403].includes(event.detail.xhr.status)) {
        window.location.href = document.body.dataset.loginUrl;
      }
    });

    document.body.addEventListener('htmx:afterSwap', (event) => {
      if (window.lucide) window.lucide.createIcons();
    });

    document.body.addEventListener('htmx:afterSettle', () => {
      if (window.lucide) window.lucide.createIcons();
    });
  }

  if (document.body.dataset.authenticated === 'true') connectNotifications();
  if (window.lucide) window.lucide.createIcons();
});

document.body.addEventListener('showToast', showToast);

let notificationSocket = null;
let notificationReconnectTimer = null;
let notificationReconnectDelay = 1000;
let notificationClosing = false;

function connectNotifications() {
  if (notificationSocket || notificationClosing) return;
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  notificationSocket = new WebSocket(`${protocol}://${window.location.host}/ws/notifications/`);

  notificationSocket.onopen = () => {
    notificationReconnectDelay = 1000;
  };

  notificationSocket.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      const notification = new CustomEvent('chat:notification', {
        cancelable: true,
        detail: data
      });
      window.dispatchEvent(notification);
      if (!notification.defaultPrevented) {
        const sender = data.sender_name || data.sender || 'New message';
        const message = data.preview || data.message || '';
        Alpine.store('toasts').add('info', `${sender}: ${message}`);
        Alpine.store('unread').increment();
      }
    } catch (error) {
      console.error('Failed to parse notification:', error);
    }
  };

  notificationSocket.onclose = () => {
    notificationSocket = null;
    if (notificationClosing) return;
    notificationReconnectTimer = setTimeout(() => {
      notificationReconnectDelay = Math.min(notificationReconnectDelay * 2, 30000);
      connectNotifications();
    }, notificationReconnectDelay);
  };

  notificationSocket.onerror = (error) => {
    console.error('Notification WebSocket error:', error);
  };
}

window.addEventListener('beforeunload', () => {
  notificationClosing = true;
  if (notificationSocket) notificationSocket.close();
  if (notificationReconnectTimer) clearTimeout(notificationReconnectTimer);
});
