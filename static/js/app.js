// Global app JavaScript for DevBlog
// Runs once at page load, before Alpine.js initialization

// Alpine stores - register before Alpine.init
document.addEventListener('alpine:init', () => {
  Alpine.store('toasts', {
    items: [],
    counter: 0,
    add(type, message) {
      let item = {
        id: ++this.counter,
        type: type || 'info',
        message,
        remaining: 4000,
        paused: false,
        timer: null
      };
      this.items.push(item);
      this.tick(item);
      return item.id;
    },
    tick(item) {
      item.timer = setTimeout(() => {
        if (item.paused) {
          this.tick(item);
          return;
        }
        this.remaining = 0;
        this.remove(item.id);
      }, item.remaining);
    },
    remove(id) {
      let item = this.items.find(x => x.id === id);
      if (item?.timer) clearTimeout(item.timer);
      this.items = this.items.filter(x => x.id !== id);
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
      this.count++;
    }
  });
});

// HTMX global event handlers
document.body.addEventListener('htmx:beforeRequest', (evt) => {
  // Show global loading bar
  const progressBar = document.querySelector('.htmx-progress-bar');
  if (progressBar) {
    progressBar.style.width = '0%';
    progressBar.style.opacity = '1';
  }
});

document.body.addEventListener('htmx:afterRequest', (evt) => {
  // Hide global loading bar
  const progressBar = document.querySelector('.htmx-progress-bar');
  if (progressBar) {
    progressBar.style.width = '100%';
    setTimeout(() => {
      progressBar.style.opacity = '0';
    }, 300);
  }
});

document.body.addEventListener('htmx:responseError', (evt) => {
  const xhr = evt.detail.xhr;
  if (xhr.status === 401 || xhr.status === 403) {
    // Redirect to login on auth errors
    window.location.href = '/login/';
  } else {
    // Show error toast
    Alpine.store('toasts').add('error', 'Something went wrong. Please try again.');
  }
});

document.body.addEventListener('htmx:afterSwap', (evt) => {
  // Reinitialize Lucide icons after content swap
  if (typeof lucide !== 'undefined') {
    lucide.createIcons();
  }
});

// Listen for HX-Trigger header showToast events
document.body.addEventListener('htmx:afterProcess', (evt) => {
  const xhr = evt.detail.xhr;
  const triggerHeader = xhr.getResponseHeader('HX-Trigger');
  if (triggerHeader) {
    try {
      const triggerData = JSON.parse(triggerHeader);
      if (triggerData.showToast) {
        const { message, type } = triggerData.showToast;
        Alpine.store('toasts').add(type || 'info', message);
      }
    } catch (e) {
      console.error('Failed to parse HX-Trigger header:', e);
    }
  }
});

// WebSocket notification connection (for authenticated users)
let notificationSocket = null;
let notificationReconnectTimer = null;
let notificationReconnectDelay = 1000;

function connectNotifications() {
  const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
  const wsPath = `${protocol}://${window.location.host}/ws/notifications/`;

  if (notificationSocket) {
    return; // Already connected
  }

  try {
    notificationSocket = new WebSocket(wsPath);

    notificationSocket.onopen = () => {
      console.log('Notification WebSocket connected');
      notificationReconnectDelay = 1000; // Reset delay on successful connect
    };

    notificationSocket.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        // Show toast notification
        Alpine.store('toasts').add('info', `${data.sender}: ${data.message}`);
        // Increment unread badge
        Alpine.store('unread').increment();
      } catch (e) {
        console.error('Failed to parse notification:', e);
      }
    };

    notificationSocket.onclose = () => {
      console.log('Notification WebSocket closed');
      notificationSocket = null;
      // Reconnect with exponential backoff
      notificationReconnectTimer = setTimeout(() => {
        notificationReconnectDelay = Math.min(notificationReconnectDelay * 2, 30000);
        connectNotifications();
      }, notificationReconnectDelay);
    };

    notificationSocket.onerror = (err) => {
      console.error('Notification WebSocket error:', err);
    };
  } catch (e) {
    console.error('Failed to connect to notifications:', e);
  }
}

// Connect notifications on page load if authenticated
document.addEventListener('DOMContentLoaded', () => {
  // Check if user is authenticated (check for avatar or other auth indicator)
  const authIndicator = document.querySelector('[data-authenticated="true"]');
  if (authIndicator) {
    connectNotifications();
  }
});

// Cleanup on page unload
window.addEventListener('beforeunload', () => {
  if (notificationSocket) {
    notificationSocket.close();
  }
  if (notificationReconnectTimer) {
    clearTimeout(notificationReconnectTimer);
  }
});
